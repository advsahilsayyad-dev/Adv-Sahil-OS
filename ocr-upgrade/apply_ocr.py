"""Phase 8: owner-scoped local OCR search."""
from pathlib import Path
import argparse
import json

DART = r"""import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:cryptography/cryptography.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:pdfx/pdfx.dart' as pdfx;
import 'package:sqflite/sqflite.dart';
import 'package:tesseract_ocr/tesseract_ocr.dart';
import 'package:tesseract_ocr/ocr_engine_config.dart';
import 'document_store.dart';
import 'glass_choice.dart';

const ocrLanguages = {'eng': 'English', 'mar': 'मराठी', 'hin': 'हिन्दी'};
const maxOcrPages = 60;
String escapeLike(String s) => s.replaceAll(r'\', r'\\').replaceAll('%', r'\%').replaceAll('_', r'\_');

class PageIndex {
  PageIndex(this.db, this.fts);
  final Database db;
  final bool fts;
  static Future<PageIndex> open(String path) async {
    final db = await openDatabase(path);
    try {
      await db.execute('CREATE TABLE IF NOT EXISTS ocr_pages(doc_id TEXT NOT NULL,digest TEXT NOT NULL,page INTEGER NOT NULL,body TEXT NOT NULL,PRIMARY KEY(doc_id,page))');
      var enabled = true;
      try {
        await db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(doc_id UNINDEXED,digest UNINDEXED,page UNINDEXED,body, tokenize='unicode61 remove_diacritics 0')");
      } on DatabaseException { enabled = false; }
      return PageIndex(db, enabled);
    } catch (_) { await db.close(); rethrow; }
  }
  Future<void> replace(String id, String digest, List<String> pages) async {
    if (pages.isEmpty || pages.length > maxOcrPages ||
        pages.any((s) => s.length > 200000)) throw ArgumentError('Invalid pages');
    await db.transaction((txn) async {
      await txn.delete('ocr_pages', where: 'doc_id=?', whereArgs: [id]);
      if (fts) await txn.delete('documents_fts', where: 'doc_id=?', whereArgs: [id]);
      for (var i=0;i<pages.length;i++) {
        final row = {'doc_id': id, 'digest': digest, 'page': i+1, 'body': pages[i]};
        await txn.insert('ocr_pages', row);
        if (fts) await txn.insert('documents_fts', row);
      }
    });
  }
  Future<void> clear() async {
    await db.transaction((txn) async {
      await txn.delete('ocr_pages');
      if (fts) await txn.delete('documents_fts');
    });
  }
  Future<List<Map<String,Object?>>> search(String input) async {
    final q = input.trim();
    if (q.length < 2 || q.length > 160) return [];
    final hits = <String,Map<String,Object?>>{};
    void add(List<Map<String,Object?>> rows) {
      for (final r in rows) { hits[[r['doc_id'],r['page']].join(':')] = r; }
    }
    if (fts) {
      try {
        add(await db.rawQuery('SELECT doc_id,digest,page,body FROM documents_fts WHERE documents_fts MATCH ? LIMIT 200',
          ['"' + q.replaceAll('"','""') + '"']));
      } on DatabaseException { /* Literal fallback handles script marks. */ }
    }
    add(await db.rawQuery(r"SELECT doc_id,digest,page,body FROM ocr_pages WHERE body LIKE ? ESCAPE '\' LIMIT 200",
      ['%' + escapeLike(q) + '%']));
    return hits.values.toList();
  }
}

Future<String> recognize(File file, String lang, Directory temp) async {
  if (!ocrLanguages.containsKey(lang)) throw ArgumentError('Invalid language');
  if (Platform.isAndroid) {
    return TesseractOcr.extractText(file.path,
      config: OCRConfig(language: lang, engine: OCREngine.tesseract));
  }
  if (!Platform.isWindows) throw const FormatException('Unsupported OCR platform');
  final data = await Directory(p.join(temp.path,'tessdata')).create();
  final model = File(p.join(data.path,lang + '.traineddata'));
  if (!await model.exists()) {
    final bytes = await rootBundle.load('assets/tessdata/' + lang + '.traineddata');
    await model.writeAsBytes(bytes.buffer.asUint8List(bytes.offsetInBytes,bytes.lengthInBytes));
  }
  final installed = p.join(Platform.environment['ProgramFiles'] ?? r'C:\Program Files',
    'Tesseract-OCR','tesseract.exe');
  final exe = await File(installed).exists() ? installed : 'tesseract.exe';
  final process = await Process.start(exe,[file.path,'stdout','--tessdata-dir',data.path,'-l',lang,'--oem','1'],runInShell:false);
  final output = process.stdout.transform(const Utf8Decoder(allowMalformed:true)).join();
  final errors = process.stderr.drain<void>();
  try {
    final code = await process.exitCode.timeout(const Duration(minutes:2));
    await errors;
    final text = await output;
    if (code != 0) throw const FormatException('Local Tesseract failed.');
    return text;
  } finally { process.kill(); }
}

Future<List<String>> extractPages(File file, String ext, String lang,
    bool Function() active, void Function(int,int) progress) async {
  final temp = await (await getTemporaryDirectory()).createTemp('adv_ocr_');
  try {
    if (ext != '.pdf') {
      progress(1,1);
      return [await recognize(file,lang,temp)];
    }
    final doc = await pdfx.PdfDocument.openFile(file.path);
    try {
      if (doc.pagesCount > maxOcrPages) throw const FormatException('Split PDFs larger than 60 pages before indexing.');
      final pages = <String>[];
      for (var i=1;i<=doc.pagesCount;i++) {
        if (!active()) throw const FormatException('Indexing cancelled.');
        progress(i,doc.pagesCount);
        final page = await doc.getPage(i);
        try {
          final scale = math.min(3.0,2800.0/math.max(page.width,page.height));
          final raster = await page.render(width:page.width*scale,height:page.height*scale);
          if (raster == null) throw const FormatException('Page render failed.');
          final image = File(p.join(temp.path,'page.png'));
          await image.writeAsBytes(raster.bytes,flush:true);
          pages.add(await recognize(image,lang,temp));
          await image.delete();
        } finally { await page.close(); }
      }
      return pages;
    } finally { await doc.close(); }
  } finally { await temp.delete(recursive:true); }
}

class OcrSearchPage extends StatefulWidget {
  const OcrSearchPage({super.key,required this.workspace,required this.owner,required this.isCurrent});
  final Database workspace;
  final String owner;
  final bool Function() isCurrent;
  @override
  State<OcrSearchPage> createState()=>_OcrSearchState();
}

class _OcrSearchState extends State<OcrSearchPage> {
  PageIndex? index;
  final query=TextEditingController();
  String language='mar', status='Preparing local index…';
  bool busy=true,cancel=false;
  List<Map<String,Object?>> hits=[];
  bool get active=>mounted && widget.isCurrent();
  Future<List<Map<String,Object?>>> documents()=>widget.workspace.rawQuery(
    'SELECT d.*,m.number AS case_number FROM case_documents d LEFT JOIN matters m ON d.matter_id=m.id');
  @override
  void initState(){super.initState();load();}
  Future<void> load() async {
    try {
      final local=await PageIndex.open(widget.workspace.path+'.ocr.sqlite');
      if (!active) {await local.db.close();return;}
      setState(()=>index=local);
      report(local.fts?'Local FTS5 ready.':'FTS5 unavailable: local substring search ready.');
    } catch (_) {report('Index unavailable.');}
    finally {if(active)setState(()=>busy=false);}
  }
  void report(String s){if(active)setState(()=>status=s);}
  @override
  void dispose(){cancel=true;query.dispose();index?.db.close();super.dispose();}
  Future<void> indexOne() async {
    if(busy || index==null || !active)return;
    setState(()=>busy=true);
    cancel=false;
    try {
      final docs=await documents();
      if(!active)return;
      final choices={for(final r in docs)
        if(r['archived']!=1 && {'.pdf','.png','.jpg','.jpeg'}.contains(p.extension(r['original_name'].toString()).toLowerCase()))
          r['id'].toString():[r['title'],r['case_number']??'Unlinked'].join(' · ')};
      if(choices.isEmpty){report('Import a PDF or JPG/PNG in Documents first.');return;}
      final id=await showGlassChoice<String>(context,title:'Index document',options:choices);
      if(id==null || !active)return;
      final row=docs.firstWhere((r)=>r['id']==id);
      final file=await DocumentStore.resolveStoredFile(widget.owner,row['stored_name'] as String);
      if(!await file.exists() || await file.length()!=row['byte_size']) {
        throw const FormatException('Original document unavailable or changed.');
      }
      final hash=await Sha256().hash(await file.readAsBytes());
      final digest=hash.bytes.map((b)=>b.toRadixString(16).padLeft(2,'0')).join();
      if(digest!=row['digest'])throw const FormatException('Document integrity check failed.');
      final pages=await extractPages(file,p.extension(row['original_name'].toString()).toLowerCase(),
        language,()=>active&&!cancel,(i,n)=>report('Recognizing page $i / $n'));
      if(!active || cancel)return;
      if(pages.every((s)=>s.trim().isEmpty))throw const FormatException('No text recognized. Try a clearer scan or different language.');
      await index!.replace(id,digest,pages);
      report('Indexed '+pages.length.toString()+' page(s). Verify OCR against the original.');
    } on FormatException catch(e){report(e.message);}
      catch(_){report('OCR failed. Windows requires local Tesseract installed.');}
    finally{if(active)setState((){busy=false;if(cancel)status='Cancelled; prior index retained.';});}
  }
  Future<void> find() async {
    if(busy || index==null || !active)return;
    setState((){busy=true;hits=[];});
    try{
      final matches=await index!.search(query.text);
      final docs={for(final row in await documents())row['id']:row};
      final result=<Map<String,Object?>>[];
      for(final hit in matches){
        final row=docs[hit['doc_id']];
        if(row==null || row['digest']!=hit['digest'])continue;
        final file=await DocumentStore.resolveStoredFile(widget.owner,row['stored_name'] as String);
        if(!await file.exists() || await file.length()!=row['byte_size'])continue;
        result.add({...row,'page':hit['page'],'body':hit['body']});
      }
      if(active)setState((){hits=result;status='Found '+result.length.toString()+' page(s), up to 400 candidates.';});
    }catch(_){report('Search failed.');}
    finally{if(active)setState(()=>busy=false);}
  }
  Future<void> clear() async {
    if(busy || index==null)return;
    final yes=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('Clear local search index?'),
      content:const Text('Original files and case records are retained.'),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),
        FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Clear'))]));
    if(yes!=true||!active)return;
    setState(()=>busy=true);
    try{await index!.clear();if(active)setState((){hits=[];status='Index cleared.';});}
    catch(_){report('Clear failed.');}
    finally{if(active)setState(()=>busy=false);}
  }
  @override
  Widget build(BuildContext context)=>PopScope(canPop:!busy,child:Scaffold(
    appBar:AppBar(title:const Text('Chamber OCR & Search'),actions:[
      IconButton(tooltip:'Clear local index',onPressed:busy?null:clear,icon:const Icon(Icons.delete_outline))]),
    body:ListView(padding:const EdgeInsets.all(16),children:[
      const Text('Local PDF/image recognition. Search index is stored on this device, not uploaded to sync or backup.'),
      const SizedBox(height:12),
      GlassChoiceField<String>(label:'OCR language',options:ocrLanguages,value:language,
        onChanged:busy?null:(v)=>setState(()=>language=v)),
      FilledButton.icon(onPressed:busy?null:indexOne,icon:const Icon(Icons.document_scanner_outlined),label:const Text('Index imported document')),
      if(busy)...[const LinearProgressIndicator(),TextButton(onPressed:()=>setState(()=>cancel=true),child:const Text('Cancel after current page'))],
      Text(status),
      const SizedBox(height:12),
      TextField(controller:query,enabled:!busy,maxLength:160,onSubmitted:(_)=>find(),
        decoration:const InputDecoration(labelText:'Search names, Gat numbers or text',prefixIcon:Icon(Icons.search))),
      OutlinedButton(onPressed:busy?null:find,child:const Text('Search indexed pages')),
      for(final row in hits) Card(child:ListTile(title:Text(row['title'].toString()),
        subtitle:Text([row['case_number']??'Unlinked','Page '+row['page'].toString(),row['archived']==1?'Archived':'Active'].join(' · ')),
        onTap:()=>showDialog<void>(context:context,builder:(ctx)=>AlertDialog(
          title:Text(row['title'].toString()+' · Page '+row['page'].toString()),
          content:SizedBox(width:500,child:SingleChildScrollView(child:SelectableText(row['body'].toString()))),
          actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close'))])))),
      const Text('Windows needs Tesseract installed. OCR may misread names or numbers; verify original pages.'),
    ]),
  ));
}
"""

TEST = r"""import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:adv_sahil_os/ocr_search.dart';

void main(){
  setUpAll((){sqfliteFfiInit();databaseFactory=databaseFactoryFfiNoIsolate;});
  test('page search preserves Marathi and literal characters and replaces old pages',()async{
    final index=await PageIndex.open(inMemoryDatabasePath);
    try{
      await index.replace('d1','h1',['निंबाळे गट 125/2','100% second']);
      expect((await index.search('निंबाळे')).single['page'],1);
      expect((await index.search('125/2')).single['doc_id'],'d1');
      expect((await index.search('100%')).single['page'],2);
      await index.replace('d1','h2',['new content']);
      expect(await index.search('निंबाळे'),isEmpty);
      expect((await index.search('new content')).single['digest'],'h2');
      await index.clear();
      expect(await index.search('new content'),isEmpty);
    }finally{await index.db.close();}
  });
}
"""

def once(s,a,b):
    if s.count(a)!=1:
        raise SystemExit('Unexpected OCR anchor: '+a.strip()[:100])
    return s.replace(a,b,1)

def apply(root):
    main=root/'lib/main.dart'
    s=main.read_text(encoding='utf-8')
    s=once(s,"import 'voice_drafting.dart';","import 'voice_drafting.dart';\nimport 'ocr_search.dart';")
    s=once(s,"""                                  moduleTile(
                                    'Documents',""","""                                  moduleTile(
                                    'OCR & full-text search',
                                    Icons.document_scanner_outlined,
                                    ocrSearch,
                                  ),
                                  moduleTile(
                                    'Documents',""")
    s=once(s,"  Future<void> documents() async {","""  Future<void> ocrSearch() async {
    if (editing || syncing || leaving || owner == null) return;
    final expectedOwner = owner!;
    editing = true;
    try {
      await Navigator.of(context).push(MaterialPageRoute(builder: (_) =>
        OcrSearchPage(workspace: db, owner: expectedOwner,
          isCurrent: () => owner == expectedOwner && !sessionClosing)));
    } finally {
      editing = false;
      if (mounted) autoSync();
    }
  }

  Future<void> documents() async {""")
    main.write_text(s,encoding='utf-8')
    pub=root/'pubspec.yaml'
    s=pub.read_text(encoding='utf-8')
    s=once(s,"  speech_to_text: 7.4.0","  speech_to_text: 7.4.0\n  pdfx: 2.9.2\n  tesseract_ocr: 0.6.0")
    s=once(s,"    - assets/fonts/","    - assets/fonts/\n    - assets/tessdata_config.json\n    - assets/tessdata/")
    pub.write_text(s,encoding='utf-8')
    (root/'assets/tessdata').mkdir(exist_ok=True)
    (root/'assets/tessdata_config.json').write_text(json.dumps({'files':[x+'.traineddata' for x in ['eng','mar','hin']]}),encoding='utf-8')
    (root/'lib/ocr_search.dart').write_text(DART,encoding='utf-8')
    (root/'test/ocr_search_test.dart').write_text(TEST,encoding='utf-8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    apply(parser.parse_args().source)
