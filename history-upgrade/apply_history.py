"""Case history PDF and a normal Android hand-off to the separately installed official app."""
from pathlib import Path
import argparse

DART=r"""import 'dart:io';
import 'dart:typed_data';
import 'dart:ui' as ui;
import 'package:flutter/material.dart';
import 'package:file_picker/file_picker.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;

typedef HistoryRow=Map<String,Object?>;
String historyText(HistoryRow r,String key)=>r[key]?.toString()??'';
String? historyDate(String raw){
  final s=raw.trim();
  if(s.isEmpty||s=='-'||s=='—')return '';
  final iso=RegExp(r'^(\d{4})-(\d{2})-(\d{2})$').firstMatch(s);
  final indian=RegExp(r'^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$').firstMatch(s);
  if(iso==null&&indian==null)return null;
  final y=int.parse(iso?.group(1)??indian!.group(3)!);
  final m=int.parse(iso?.group(2)??indian!.group(2)!);
  final d=int.parse(iso?.group(3)??indian!.group(1)!);
  if(y<1900||y>2200)return null;
  final date=DateTime.utc(y,m,d);
  if(date.year!=y||date.month!=m||date.day!=d)return null;
  return date.toIso8601String().split('T').first;
}
String printedDate(String value){
  final d=historyDate(value);
  if(d==null)return value;
  if(d.isEmpty)return '—';
  final parts=d.split('-');
  return [parts[2],parts[1],parts[0]].join('/');
}
List<HistoryRow> chronologicalHistory(Iterable<HistoryRow> rows){
  final indexed=rows.toList().asMap().entries.toList();
  indexed.sort((a,b){
    final x=historyDate(historyText(a.value,'hearing_date'))??'9999';
    final y=historyDate(historyText(b.value,'hearing_date'))??'9999';
    final c=x.compareTo(y);
    return c==0?a.key.compareTo(b.key):c;
  });
  return indexed.map((e)=>e.value).toList();
}
/// Import only reviewed three-column rows, never infer a proceeding from its date.
List<HistoryRow> parseCourtHistory(String raw){
  if(raw.length>500000)throw const FormatException('History text exceeds 500,000 characters.');
  final rows=<HistoryRow>[];
  for(final line in raw.split(RegExp(r'\r?\n'))){
    if(line.trim().isEmpty)continue;
    final cells=line.split('\t');
    if(cells.length!=3)throw const FormatException('Use exactly three tab-separated columns per row: date, proceedings, next date.');
    final first=cells.first.trim().toLowerCase();
    if(rows.isEmpty&&['date','hearing date','hearing_date','business date'].contains(first))continue;
    final date=historyDate(cells[0]),next=historyDate(cells[2]);
    if(date==null||date.isEmpty||next==null||cells[1].trim().isEmpty)throw const FormatException('Invalid date or empty proceedings. Check every imported row.');
    rows.add({'hearing_date':date,'proceedings':cells[1].trim(),'next_date':next});
  }
  if(rows.isEmpty)throw const FormatException('No hearing rows found.');
  if(rows.length>1000)throw const FormatException('More than 1,000 rows. Export in separate parts.');
  return chronologicalHistory(rows);
}
TextPainter _painter(String value,double width,{double size=24,bool bold=false,Color color=Colors.black}){
  return TextPainter(text:TextSpan(text:value,style:TextStyle(fontSize:size,height:1.35,color:color,
    fontFamily:'NotoSans',fontFamilyFallback:const ['NotoDevanagari'],fontWeight:bold?FontWeight.w700:FontWeight.w400)),
    textDirection:TextDirection.ltr)..layout(maxWidth:width);
}
void _paint(Canvas c,String value,double x,double y,double width,{double size=24,bool bold=false,Color color=Colors.black}){
  final p=_painter(value,width,size:size,bold:bold,color:color);
  try{p.paint(c,Offset(x,y));}finally{p.dispose();}
}

/// Uses Flutter's shaping engine for Devanagari and splits long entries at line boundaries.
Future<Uint8List> makeHistoryPdf(HistoryRow matter,List<HistoryRow> rows,{required bool courtSource,required bool Function() active})async{
  if(rows.isEmpty)throw const FormatException('No history entries to export.');
  if(rows.length>1000)throw const FormatException('More than 1,000 entries; export in parts.');
  final ordered=chronologicalHistory(rows);
  final pdf=pw.Document();
  const left=70.0,right=1120.0,col1=250.0,col2=922.0,bottom=1560.0;
  final linePaint=Paint()..color=const Color(0xff737b80)..strokeWidth=1.2;
  ui.PictureRecorder? recorder;
  Canvas? canvas;
  var y=0.0,page=0;
  void start(){
    if(!active())throw StateError('Workspace closed.');
    if(++page>200)throw const FormatException('PDF exceeds 200 pages. Export in parts.');
    final r=ui.PictureRecorder();recorder=r;
    final c=Canvas(r);canvas=c;c.drawColor(Colors.white,BlendMode.src);
    _paint(c,'CASE HISTORY / ROZNAMA',left,54,right-left,size:39,bold:true);
    final caseName=historyText(matter,'number')+'  |  '+historyText(matter,'title');
    final title=_painter(caseName,right-left,size:27,bold:true);
    var top=119.0;
    try{
      if(title.height>240)throw const FormatException('Case heading too long for this export.');
      title.paint(c,Offset(left,top));top+=title.height+12;
    }finally{title.dispose();}
    final authority=_painter(historyText(matter,'court'),right-left,size:25);
    try{
      if(authority.height>160)throw const FormatException('Court heading too long for this export.');
      authority.paint(c,Offset(left,top));top+=authority.height+12;
    }finally{authority.dispose();}
    _paint(c,courtSource?'Source: user-reviewed court history transcription':'Source: personal office hearing diary',left,top,right-left,size:22);
    top+=45;
    c.drawRect(Rect.fromLTRB(left,top,right,top+62),Paint()..color=const Color(0xffe8eef0));
    _paint(c,'Date',left+12,top+12,col1-left-24,bold:true);
    _paint(c,'Proceedings / Roznama',col1+12,top+12,col2-col1-24,bold:true);
    _paint(c,'Next date',col2+12,top+12,right-col2-24,bold:true);
    for(final x in [left,col1,col2,right]){c.drawLine(Offset(x,top),Offset(x,top+62),linePaint);}
    c.drawLine(Offset(left,top),Offset(right,top),linePaint);
    c.drawLine(Offset(left,top+62),Offset(right,top+62),linePaint);
    y=top+62;
  }
  Future<void> finish()async{
    final c=canvas!;
    _paint(c,'Office-generated copy. Not a certified court record.',left,1590,850,size:19);
    _paint(c,'Page '+page.toString(),970,1590,150,size:19);
    final picture=recorder!.endRecording();
    recorder=null;canvas=null;
    final image=await picture.toImage(1190,1684);
    try{
      final data=await image.toByteData(format:ui.ImageByteFormat.png);
      if(data==null)throw const FormatException('PDF page rendering failed.');
      final bytes=data.buffer.asUint8List(data.offsetInBytes,data.lengthInBytes);
      final raster=pw.MemoryImage(bytes);
      pdf.addPage(pw.Page(pageFormat:PdfPageFormat.a4,margin:pw.EdgeInsets.zero,
        build:(_)=>pw.Image(raster,fit:pw.BoxFit.contain)));
    }finally{image.dispose();picture.dispose();}
  }
  try{
    start();
    for(final row in ordered){
      if(!active())throw StateError('Workspace closed.');
      final stage=historyText(row,'stage'),body=historyText(row,'proceedings');
      final text=[if(stage.isNotEmpty)'Stage: '+stage,body.isEmpty?'—':body].join('\n');
      final p=_painter(text,col2-col1-24);
      try{
        final metrics=p.computeLineMetrics();
        var index=0;
        while(index<metrics.length){
          if(!active())throw StateError('Workspace closed.');
          if(bottom-y<76){await finish();start();}
          final first=metrics[index];
          final startY=first.baseline-first.ascent;
          var end=index;
          final budget=bottom-y-24;
          while(end<metrics.length&&metrics[end].baseline+metrics[end].descent-startY<=budget){end++;}
          if(end==index){await finish();start();continue;}
          final endY=end==metrics.length?p.height:metrics[end].baseline-metrics[end].ascent;
          final height=(endY-startY+24).clamp(76.0,bottom-y).toDouble();
          final c=canvas!;
          _paint(c,printedDate(historyText(row,'hearing_date'))+(index>0?'\n(cont.)':''),left+12,y+10,col1-left-24,size:21);
          _paint(c,printedDate(historyText(row,'next_date')),col2+12,y+10,right-col2-24,size:21);
          c.save();
          c.clipRect(Rect.fromLTRB(col1+12,y+10,col2-12,y+10+endY-startY));
          p.paint(c,Offset(col1+12,y+10-startY));
          c.restore();
          for(final x in [left,col1,col2,right]){c.drawLine(Offset(x,y),Offset(x,y+height),linePaint);}
          c.drawLine(Offset(left,y+height),Offset(right,y+height),linePaint);
          y+=height;index=end;
        }
      }finally{p.dispose();}
    }
    await finish();
    if(!active())throw StateError('Workspace closed.');
    return pdf.save();
  }finally{
    if(recorder!=null){recorder!.endRecording().dispose();}
  }
}

class HistoryExportPage extends StatefulWidget{
  const HistoryExportPage({super.key,required this.matter,required this.localRows,required this.isCurrent});
  final HistoryRow matter;
  final List<HistoryRow> localRows;
  final bool Function() isCurrent;
  @override State<HistoryExportPage> createState()=>_HistoryExportState();
}
class _HistoryExportState extends State<HistoryExportPage>{
  final input=TextEditingController();
  List<HistoryRow> reviewed=[];
  bool court=false,busy=false,confirmed=false;
  String status='';
  bool get active=>mounted&&widget.isCurrent();
  @override void dispose(){input.dispose();super.dispose();}
  void review(){
    try{final rows=parseCourtHistory(input.text);setState((){reviewed=rows;confirmed=false;status=rows.length.toString()+' imported rows. Check against the official case record.';});}
    on FormatException catch(e){setState((){reviewed=[];confirmed=false;status=e.message;});}
  }
  Future<void> save()async{
    if(!active||busy||(court&&!confirmed))return;
    final rows=court?reviewed:widget.localRows;
    setState(()=>busy=true);
    try{
      final bytes=await makeHistoryPdf(widget.matter,rows,courtSource:court,active:()=>active);
      if(!active)return;
      final name=historyText(widget.matter,'number').replaceAll(RegExp(r'[^A-Za-z0-9_-]'),'_');
      final target=await FilePicker.platform.saveFile(fileName:'Case-history-'+name+'.pdf',type:FileType.custom,allowedExtensions:['pdf'],bytes:bytes);
      if(target==null||!active)return;
      if(Platform.isWindows)await File(target).writeAsBytes(bytes,flush:true);
      if(active)setState(()=>status='PDF saved.');
    }on FormatException catch(e){if(active)setState(()=>status=e.message);}
    catch(_){if(active)setState(()=>status='Could not export PDF. Check available memory and destination.');}
    finally{if(active)setState(()=>busy=false);}
  }
  @override Widget build(BuildContext context){
    final rows=court?reviewed:chronologicalHistory(widget.localRows);
    return PopScope(canPop:!busy,child:Scaffold(appBar:AppBar(title:const Text('Download case history PDF')),
      body:ListView(padding:const EdgeInsets.all(16),children:[
        Text(historyText(widget.matter,'number'),style:Theme.of(context).textTheme.titleLarge),
        Text(historyText(widget.matter,'title')),
        const SizedBox(height:12),
        SwitchListTile(value:court,onChanged:busy?null:(v)=>setState((){court=v;confirmed=false;status='';}),
          title:const Text('Court history transcription'),subtitle:const Text('Off: export all saved personal Roznama entries. On: review pasted court rows.')),
        if(court)...[
          const Text('Copy or transcribe the official case history into three tab-separated columns: hearing date, proceedings, next date. Dates: DD/MM/YYYY or YYYY-MM-DD. No automatic court retrieval.'),
          TextField(controller:input,maxLines:7,enabled:!busy,onChanged:(_)=>setState((){reviewed=[];confirmed=false;}),
            decoration:const InputDecoration(hintText:'Date[TAB]Proceedings[TAB]Next date')),
          OutlinedButton(onPressed:busy?null:review,child:const Text('Review imported rows')),
          CheckboxListTile(value:confirmed,onChanged:busy||reviewed.isEmpty?null:(v)=>setState(()=>confirmed=v??false),
            title:const Text('I checked the case identity and every row against the official history.')),
        ],
        Text(rows.length.toString()+' entries · oldest first'),
        const Text('A4 PDF, three columns, page numbers, Marathi/Hindi/English shaping. Image-based, not a certified or searchable court copy.'),
        for(final r in rows)ListTile(title:Text(printedDate(historyText(r,'hearing_date'))+' → '+printedDate(historyText(r,'next_date'))),
          subtitle:Text(historyText(r,'proceedings'))),
        if(busy)const LinearProgressIndicator(),
        Text(status),
        FilledButton.icon(onPressed:busy||rows.isEmpty||(court&&!confirmed)?null:save,
          icon:const Icon(Icons.picture_as_pdf_outlined),label:const Text('Download PDF')),
      ])));
  }
}
"""

TEST=r"""import 'package:flutter_test/flutter_test.dart';
import 'package:adv_sahil_os/history_pdf.dart';
void main(){
  test('court rows retain Marathi proceedings and sort chronologically',(){
    final rows=parseCourtHistory('Date\tProceedings\tNext date\n12/12/2026\tयुक्तिवाद झाला\t20/12/2026\n01/12/2026\tNotice issued\t12/12/2026');
    expect(rows.first['hearing_date'],'2026-12-01');
    expect(rows.last['proceedings'],'युक्तिवाद झाला');
    expect(printedDate(rows.last['next_date'] as String),'20/12/2026');
    expect(()=>parseCourtHistory('30/02/2026\tWrong date\t-'),throwsFormatException);
    expect(()=>parseCourtHistory('12/12/2026\tMissing column'),throwsFormatException);
  });
  test('history export ordering keeps same-day entries and missing next date',(){
    final rows=parseCourtHistory('12/12/2026\tFirst hearing\t-\n12/12/2026\tSecond hearing\t20/12/2026');
    expect(rows.length,2);
    expect(rows.first['proceedings'],'First hearing');
    expect(rows.first['next_date'],'');
  });
}
"""

HANDOFF=r"""  Future<void> openOfficialApp([String? cnr])async{
    if(!active||busy)return;
    if(!Platform.isAndroid){message('The official APK is Android-only. Use the court browser on Windows.');return;}
    try{
      if(cnr!=null){
        await Clipboard.setData(ClipboardData(text:cnr));
        if(!active)return;
      }
      const intent=AndroidIntent(action:'android.intent.action.MAIN',
        category:'android.intent.category.LAUNCHER',
        package:'in.gov.ecourts.eCourtsServices',
        componentName:'in.gov.ecourts.eCourtsServices.MainActivity');
      await intent.launch();
    }catch(_){message('Install or open the official eCourts Services app from Google Play. No automatic case data return is available.');}
  }

"""

def once(s,a,b):
    if s.count(a)!=1:raise SystemExit('Unexpected court history anchor: '+a[:120])
    return s.replace(a,b,1)

def apply(root):
    main=root/'lib/main.dart'
    s=main.read_text(encoding='utf-8')
    s=once(s,"import 'case_preparation.dart';","import 'case_preparation.dart';\nimport 'history_pdf.dart';")
    s=once(s,"              if(history.isEmpty)const DeskEmpty('No hearing history','Record a hearing to begin the timeline.'),","""              OutlinedButton.icon(onPressed:()async{
                if(privacyLocked.value)return;
                await Navigator.push(context,MaterialPageRoute(builder:(_)=>HistoryExportPage(
                  matter:m,localRows:List.of(history),isCurrent:currentSessionGuard())));
              },icon:const Icon(Icons.picture_as_pdf_outlined),label:const Text('Download case history PDF')),
              if(history.isEmpty)const DeskEmpty('No hearing history','Record a hearing to begin the timeline.'),""")
    main.write_text(s,encoding='utf-8')
    finder=root/'lib/court_finder.dart'
    s=finder.read_text(encoding='utf-8')
    s=once(s,"import 'dart:io';","import 'dart:io';\nimport 'package:android_intent_plus/android_intent.dart';")
    s=once(s,"  Future<void> importFile()async{",HANDOFF+"  Future<void> importFile()async{")
    s=once(s,"          const Text('Live details are shown by the official court service, not fetched by an automatic API.'),","""          if(Platform.isAndroid)OutlinedButton.icon(onPressed:busy?null:()=>openOfficialApp(mode=='cnr'?normalizeCnr(input.text):null),
            icon:const Icon(Icons.open_in_new),label:const Text('Open official eCourts app (copy CNR if valid)')),
          const Text('Official app opens separately; paste the copied CNR there. It controls its own verification. Case data is not returned automatically.'),
          const Text('Live details are shown by the official court service, not fetched by an automatic API.'),""")
    s=once(s,"            TextButton(onPressed:busy?null:()=>link(r),child:const Text('Link matter')),","""            if(Platform.isAndroid)TextButton.icon(onPressed:busy?null:()=>openOfficialApp(r.cnr),icon:const Icon(Icons.open_in_new),label:const Text('Copy CNR & open eCourts')),
            TextButton(onPressed:busy?null:()=>link(r),child:const Text('Link matter')),""")
    finder.write_text(s,encoding='utf-8')
    pub=root/'pubspec.yaml'
    s=pub.read_text(encoding='utf-8')
    s=once(s,"  url_launcher: 6.3.1","  url_launcher: 6.3.1\n  android_intent_plus: 5.3.1")
    pub.write_text(s,encoding='utf-8')
    (root/'lib/history_pdf.dart').write_text(DART,encoding='utf-8')
    (root/'test/history_pdf_test.dart').write_text(TEST,encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    apply(p.parse_args().source)
