"""Phase 10: ordered annexure copies and portable document export."""
from pathlib import Path
import argparse

DART=r"""import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'dart:typed_data';
import 'dart:ui' as ui;
import 'package:archive/archive.dart';
import 'package:cryptography/cryptography.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:pdfx/pdfx.dart' as pdfx;
import 'package:sqflite/sqflite.dart';
import 'document_store.dart';
import 'glass_choice.dart';

const maxBundlePages=60;
const maxBundleBytes=96*1024*1024;
const entriesPerIndex=12;

class AnnexureRange {
  const AnnexureRange(this.label,this.title,this.first,this.last);
  final String label,title;
  final int first,last;
}
List<AnnexureRange> planAnnexures(List<String> titles,List<int> counts){
  if(titles.isEmpty||titles.length!=counts.length||
      counts.any((n)=>n<=0)||counts.fold(0,(a,b)=>a+b)>maxBundlePages){
    throw ArgumentError('Invalid page count or selection exceeds 60 source pages.');
  }
  var cursor=(titles.length+entriesPerIndex-1)~/entriesPerIndex+1;
  final result=<AnnexureRange>[];
  for(var i=0;i<titles.length;i++){
    result.add(AnnexureRange('A-'+(i+1).toString(),titles[i],cursor,cursor+counts[i]-1));
    cursor+=counts[i];
  }
  return result;
}
String safePart(String value){
  final s=value.replaceAll(RegExp(r'[<>:"/\\|?*\x00-\x1f]'),'_').replaceAll(RegExp(r'^[ .]+|[ .]+$'),'');
  return s.isEmpty?'Document':s.substring(0,math.min(90,s.length));
}
String csvCell(String value){
  final safe=RegExp(r'^\s*[=+\-@]').hasMatch(value)? "'"+value:value;
  return '"'+safe.replaceAll('"','""')+'"';
}
String indexCsv(List<AnnexureRange> ranges)=>
  '\ufeffAnnexure,Document,From page,To page\r\n'+ranges.map((r)=>
    [csvCell(r.label),csvCell(r.title),r.first,r.last].join(',')).join('\r\n');

Future<Uint8List> verifiedBytes(String owner,Map<String,Object?> row)async{
  final file=await DocumentStore.resolveStoredFile(owner,row['stored_name'] as String);
  if(!await file.exists()||await file.length()!=row['byte_size'])throw const FormatException('A source file is missing or changed.');
  if(await file.length()>32*1024*1024)throw const FormatException('A source file exceeds 32 MB.');
  final bytes=await file.readAsBytes();
  final hash=await Sha256().hash(bytes);
  final digest=hash.bytes.map((b)=>b.toRadixString(16).padLeft(2,'0')).join();
  if(digest!=row['digest'])throw const FormatException('A source document failed its integrity check.');
  return bytes;
}

/// Render the index with Flutter text shaping so Marathi/Hindi titles remain legible.
Future<Uint8List> indexImage(List<AnnexureRange> rows,int part,int total)async{
  final recorder=ui.PictureRecorder();
  final canvas=Canvas(recorder);
  canvas.drawColor(Colors.white,BlendMode.src);
  void draw(String value,double x,double y,double width,double size,{bool bold=false,int lines=2}){
    final painter=TextPainter(
      text:TextSpan(text:value,style:TextStyle(color:Colors.black,fontSize:size,
        fontFamily:'NotoSans',fontFamilyFallback:const ['NotoDevanagari'],
        fontWeight:bold?FontWeight.w700:FontWeight.w400)),
      textDirection:TextDirection.ltr,maxLines:lines,ellipsis:'…');
    painter.layout(maxWidth:width);
    painter.paint(canvas,Offset(x,y));
    painter.dispose();
  }
  draw('INDEX / LIST OF DOCUMENTS',80,75,1000,40,bold:true,lines:1);
  draw('Adv.Sahil.OS | Compiled working copy',80,140,1000,26,lines:1);
  draw('Annexure',80,220,175,27,bold:true,lines:1);
  draw('Document',265,220,640,27,bold:true,lines:1);
  draw('Pages',925,220,180,27,bold:true,lines:1);
  for(var i=0;i<rows.length;i++){
    final r=rows[i], y=280.0+i*101;
    canvas.drawLine(Offset(80,y-10),Offset(1110,y-10),Paint()..color=Colors.grey.shade300..strokeWidth=2);
    draw(r.label,80,y,175,27,lines:1);
    draw(r.title,265,y,640,27);
    draw(r.first==r.last?r.first.toString():r.first.toString()+'–'+r.last.toString(),925,y,180,27,lines:1);
  }
  draw('Index '+part.toString()+' / '+total.toString()+
    ' • Verify source documents before filing.',80,1570,1020,23,lines:1);
  final picture=recorder.endRecording();
  final image=await picture.toImage(1190,1684);
  try{
    final data=await image.toByteData(format:ui.ImageByteFormat.png);
    if(data==null)throw const FormatException('Index rendering failed.');
    return data.buffer.asUint8List(data.offsetInBytes,data.lengthInBytes);
  }finally{image.dispose();picture.dispose();}
}

void addCopyPage(pw.Document output,Uint8List bytes,int number,{required bool watermark,required bool index}){
  final image=pw.MemoryImage(bytes);
  output.addPage(pw.Page(pageFormat:PdfPageFormat.a4,margin:const pw.EdgeInsets.all(22),
    build:(_)=>pw.Column(children:[
      pw.Expanded(child:pw.Stack(children:[
        pw.Center(child:pw.Image(image,fit:pw.BoxFit.contain)),
        if(watermark&&!index)
          pw.Center(child:pw.Transform.rotate(angle:-0.55,child:pw.Text('Adv.Sahil.OS',
            style:pw.TextStyle(fontSize:44,color:const PdfColor(0.80,0.80,0.80,0.45))))),
      ])),
      pw.SizedBox(height:5),
      pw.Text('Page '+number.toString(),style:const pw.TextStyle(fontSize:10)),
    ])));
}

Future<Uint8List> compileAnnexures(String owner,List<Map<String,Object?>> rows,
    {required bool watermark,required bool Function() active,
     required void Function(String) report})async{
  if(rows.isEmpty||rows.length>60)throw const FormatException('Select 1–60 documents.');
  final counts=<int>[];
  for(final row in rows){
    if(!active())throw const FormatException('Cancelled.');
    if(!row['original_name'].toString().toLowerCase().endsWith('.pdf'))throw const FormatException('PDF compilation accepts PDFs only. Use ZIP for other types.');
    final bytes=await verifiedBytes(owner,row);
    final doc=await pdfx.PdfDocument.openData(bytes);
    try{counts.add(doc.pagesCount);}finally{await doc.close();}
    if(counts.fold(0,(a,b)=>a+b)>maxBundlePages)throw const FormatException('Maximum 60 source pages per compilation.');
  }
  final ranges=planAnnexures(rows.map((r)=>r['title'].toString()).toList(),counts);
  final output=pw.Document();
  var number=0, totalRaster=0;
  final indexCount=(ranges.length+entriesPerIndex-1)~/entriesPerIndex;
  for(var i=0;i<indexCount;i++){
    if(!active())throw const FormatException('Cancelled.');
    final bytes=await indexImage(ranges.skip(i*entriesPerIndex).take(entriesPerIndex).toList(),i+1,indexCount);
    totalRaster+=bytes.length;
    addCopyPage(output,bytes,++number,watermark:false,index:true);
  }
  for(var j=0;j<rows.length;j++){
    final doc=await pdfx.PdfDocument.openData(await verifiedBytes(owner,rows[j]));
    try{
      if(doc.pagesCount!=counts[j])throw const FormatException('Source page count changed.');
      for(var i=1;i<=doc.pagesCount;i++){
        if(!active())throw const FormatException('Cancelled.');
        report('Compiling '+ranges[j].label+' · page '+i.toString()+' / '+doc.pagesCount.toString());
        final page=await doc.getPage(i);
        try{
          final scale=math.min(4.0,2400.0/math.max(page.width,page.height));
          final raster=await page.render(width:page.width*scale,height:page.height*scale,
            format:pdfx.PdfPageImageFormat.jpeg,backgroundColor:'#FFFFFF');
          if(raster==null)throw const FormatException('Source page rendering failed.');
          totalRaster+=raster.bytes.length;
          if(totalRaster>maxBundleBytes)throw const FormatException('Compilation exceeds memory budget. Split the bundle.');
          addCopyPage(output,raster.bytes,++number,watermark:watermark,index:false);
        }finally{await page.close();}
      }
    }finally{await doc.close();}
  }
  if(!active())throw const FormatException('Cancelled.');
  return output.save();
}

Future<Uint8List> portableZip(String owner,List<Map<String,Object?>> rows,
    bool Function() active)async{
  if(rows.isEmpty||rows.length>60)throw const FormatException('Select 1–60 documents.');
  final archive=Archive();
  var total=0;
  final manifest=StringBuffer('\ufeffFile,Title,Case reference,SHA-256\r\n');
  for(var i=0;i<rows.length;i++){
    if(!active())throw const FormatException('Cancelled.');
    final row=rows[i], bytes=await verifiedBytes(owner,rows[i]);
    total+=bytes.length;
    if(total>maxBundleBytes)throw const FormatException('ZIP exceeds 96 MB source limit.');
    final folder=safePart(row['case_number']?.toString()??'Unlinked');
    final name=folder+'/'+(i+1).toString().padLeft(3,'0')+'_'+safePart(row['original_name'].toString());
    archive.addFile(ArchiveFile(name,bytes.length,bytes));
    manifest.writeln([name,row['title'].toString(),row['case_number']?.toString()??'',row['digest'].toString()].map(csvCell).join(','));
  }
  final csv=utf8.encode(manifest.toString());
  archive.addFile(ArchiveFile('Document-index.csv',csv.length,csv));
  return Uint8List.fromList(ZipEncoder().encode(archive));
}

class AnnexurePage extends StatefulWidget{
  const AnnexurePage({super.key,required this.database,required this.owner,required this.isCurrent});
  final Database database;
  final String owner;
  final bool Function() isCurrent;
  @override State<AnnexurePage> createState()=>_AnnexureState();
}
class _AnnexureState extends State<AnnexurePage>{
  List<Map<String,Object?>> rows=[],selected=[];
  String filter='All',status='Loading documents…';
  bool busy=true,cancel=false,watermark=false;
  bool get active=>mounted&&widget.isCurrent();
  @override void initState(){super.initState();load();}
  void report(String value){if(active)setState(()=>status=value);}
  Future<void> load()async{
    try{
      final data=await widget.database.rawQuery('SELECT d.*,m.number AS case_number FROM case_documents d LEFT JOIN matters m ON d.matter_id=m.id WHERE d.archived=0 ORDER BY d.title');
      if(active)setState((){rows=data;status='Select documents in desired order.';});
    }catch(_){report('Documents could not be loaded.');}
    finally{if(active)setState(()=>busy=false);}
  }
  void move(int index,int delta){
    final target=index+delta;
    if(target<0||target>=selected.length)return;
    setState((){final row=selected.removeAt(index);selected.insert(target,row);});
  }
  Future<void> export(bool zip)async{
    if(busy||selected.isEmpty||!active)return;
    final confirm=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
      title:Text(zip?'Export original file copies?':'Create rasterized filing copy?'),
      content:Text(zip?'ZIP contains unencrypted copies. Choose a trusted destination; a OneDrive folder may sync them externally.':
        'Compilation creates an A4 image-based copy with index and page numbers. Searchable text, form fields, links and digital signatures are not preserved. Original files remain untouched. Verify every page before filing.'),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),
        FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Continue'))]));
    if(confirm!=true||!active)return;
    setState((){busy=true;cancel=false;status='Preparing export…';});
    try{
      final chosen=List<Map<String,Object?>>.of(selected);
      final bytes=zip?await portableZip(widget.owner,chosen,()=>active&&!cancel):
        await compileAnnexures(widget.owner,chosen,watermark:watermark,active:()=>active&&!cancel,report:report);
      if(!active||cancel)return;
      final path=await FilePicker.platform.saveFile(dialogTitle:'Save working copy',
        fileName:zip?'Case-documents.zip':'Annexure-bundle.pdf',type:FileType.any,bytes:bytes);
      if(path==null||!active||cancel){report('Export cancelled.');return;}
      if(Platform.isWindows||Platform.isLinux||Platform.isMacOS){
        await File(path).writeAsBytes(bytes,flush:true);
      }
      report('Export saved. Originals unchanged.');
    }on FormatException catch(e){report(e.message);}
    catch(_){report('Export failed. Check source PDFs and available memory.');}
    finally{if(active)setState((){busy=false;if(cancel)status='Cancelled.';});}
  }
  @override Widget build(BuildContext context){
    final options={'All':'All cases',for(final row in rows)
      if(row['matter_id']!=null)row['matter_id'].toString():row['case_number'].toString()};
    final visible=rows.where((r)=>filter=='All'||r['matter_id']==filter);
    return PopScope(canPop:!busy,child:Scaffold(
      appBar:AppBar(title:const Text('Annexure compiler & file export')),
      body:ListView(padding:const EdgeInsets.all(16),children:[
        const Text('Select imported documents, arrange the order, then export a derivative PDF or case-folder ZIP.'),
        if(busy)...[const LinearProgressIndicator(),TextButton(onPressed:()=>setState(()=>cancel=true),child:const Text('Cancel after current page'))],
        Text(status),
        const SizedBox(height:12),
        GlassChoiceField<String>(label:'Case filter',value:filter,options:options,
          onChanged:busy?null:(v)=>setState(()=>filter=v)),
        for(final row in visible)
          CheckboxListTile(value:selected.any((r)=>r['id']==row['id']),
            title:Text(row['title'].toString()),subtitle:Text(row['case_number']?.toString()??'Unlinked'),
            onChanged:busy?null:(v)=>setState((){
              if(v==true){if(selected.length<60)selected.add(row);}
              else{selected.removeWhere((r)=>r['id']==row['id']);}
            })),
        const Divider(),
        Text('Selected order ('+selected.length.toString()+')',style:Theme.of(context).textTheme.titleLarge),
        for(var i=0;i<selected.length;i++)ListTile(
          leading:Text('A-'+(i+1).toString()),title:Text(selected[i]['title'].toString()),
          trailing:Row(mainAxisSize:MainAxisSize.min,children:[
            IconButton(tooltip:'Move up',onPressed:busy||i==0?null:()=>move(i,-1),icon:const Icon(Icons.arrow_upward)),
            IconButton(tooltip:'Move down',onPressed:busy||i==selected.length-1?null:()=>move(i,1),icon:const Icon(Icons.arrow_downward)),
          ])),
        SwitchListTile(title:const Text('Add chamber watermark to copy'),value:watermark,
          onChanged:busy?null:(v)=>setState(()=>watermark=v)),
        FilledButton.icon(onPressed:busy||selected.isEmpty?null:()=>export(false),
          icon:const Icon(Icons.picture_as_pdf),label:const Text('Compile PDF with index and numbering')),
        OutlinedButton.icon(onPressed:busy||selected.isEmpty?null:()=>export(true),
          icon:const Icon(Icons.folder_zip_outlined),label:const Text('Export originals in case-folder ZIP')),
        const Text('Windows: save the ZIP or PDF to a chosen OneDrive folder if desired. Android: choose an available save location. Word editing continues through the existing DOCX export and working-copy workflow. No Microsoft account connection is implied.'),
      ]),
    ));
  }
}
"""

TEST=r"""import 'package:flutter_test/flutter_test.dart';
import 'package:adv_sahil_os/annexure_compiler.dart';
void main(){
  test('index pages count toward sequential annexure numbers',(){
    final rows=planAnnexures(['First','Second'],[2,3]);
    expect(rows.first.first,2);
    expect(rows.first.last,3);
    expect(rows.last.first,4);
    expect(rows.last.last,6);
    final multi=planAnnexures(List.generate(13,(i)=>'Doc '+i.toString()),List.filled(13,1));
    expect(multi.first.first,3);
    expect(multi.last.last,15);
    expect(()=>planAnnexures(['Too long'],[61]),throwsArgumentError);
  });
  test('portable names and index prevent path traversal and CSV formulas',(){
    expect(safePart('../a/b'),'_a_b');
    expect(csvCell('=1+2'),contains("'=1+2"));
    expect(csvCell('A "quote"'),'"A ""quote"""');
    expect(indexCsv(planAnnexures(['मराठी'],[1])),contains('मराठी'));
  });
}
"""

def once(s,a,b):
    if s.count(a)!=1:
        raise SystemExit('Unexpected annexure anchor: '+a.strip()[:100])
    return s.replace(a,b,1)

def apply(root):
    main=root/'lib/main.dart'
    s=main.read_text(encoding='utf-8')
    s=once(s,"import 'legal_tools.dart';","import 'legal_tools.dart';\nimport 'annexure_compiler.dart';")
    s=once(s,"""                                  moduleTile(
                                    'Legal calculators & laws',""","""                                  moduleTile(
                                    'Annexure compiler',
                                    Icons.picture_as_pdf_outlined,
                                    annexureCompiler,
                                  ),
                                  moduleTile(
                                    'Legal calculators & laws',""")
    s=once(s,"  Future<void> legalTools() async {","""  Future<void> annexureCompiler() async {
    if (editing || syncing || leaving || owner == null) return;
    final expectedOwner = owner!;
    editing = true;
    try {
      await Navigator.of(context).push(MaterialPageRoute(builder: (_) =>
        AnnexurePage(database: db, owner: expectedOwner,
          isCurrent: () => owner == expectedOwner && !sessionClosing)));
    } finally {
      editing = false;
      if (mounted) autoSync();
    }
  }

  Future<void> legalTools() async {""")
    main.write_text(s,encoding='utf-8')
    (root/'lib/annexure_compiler.dart').write_text(DART,encoding='utf-8')
    (root/'test/annexure_compiler_test.dart').write_text(TEST,encoding='utf-8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    apply(parser.parse_args().source)
