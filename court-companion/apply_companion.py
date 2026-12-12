"""Free official-app companion: convert reviewed CNRs into durable office matters.
Does not impersonate the official app or access private app storage."""
from pathlib import Path
import argparse

DART=r"""import 'package:flutter/material.dart';
import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';
import 'revenue_record.dart';
import 'history_pdf.dart';

typedef OfficeRow=Map<String,Object?>;
String officeCnr(OfficeRow row){
  final record=RevenueRecord.decode(row['notes']?.toString()??'',row['status']?.toString()??'');
  return (record.fields['cnr']??'').trim().toUpperCase();
}
String _normalized(String s)=>s.trim().toLowerCase().replaceAll(RegExp(r'\s+'),' ');
class ReviewedCourtCase{
  const ReviewedCourtCase({required this.cnr,required this.number,required this.title,required this.court,
    required this.status,this.client='',this.stage='',this.nextDate=''});
  final String cnr,number,title,court,status,client,stage,nextDate;
  OfficeRow toRow(String id){
    if(!RegExp(r'^[A-Z]{4}[0-9]{12}$').hasMatch(cnr))throw const FormatException('Invalid CNR.');
    if(number.trim().isEmpty||title.trim().isEmpty||court.trim().isEmpty)throw const FormatException('Case number, parties and court are required.');
    if(!['Pending','Disposed','Archived'].contains(status))throw const FormatException('Choose the reviewed case status.');
    final date=historyDate(nextDate);
    if(date==null)throw const FormatException('Invalid next hearing date.');
    final lifecycle=status=='Pending'?'Active':status;
    return {'id':id,'number':number.trim(),'title':title.trim(),'court':court.trim(),'client':client.trim(),
      'stage':stage.trim(),'status':status,'next_date':date.isEmpty?null:date,
      'notes':RevenueRecord(notes:'',lifecycle:lifecycle,fields:{'cnr':cnr}).encode()};
  }
}
Future<OfficeRow> registerReviewedCase(Database database,ReviewedCourtCase input,bool Function() active)async{
  if(!active())throw StateError('Workspace unavailable.');
  final row=input.toRow(const Uuid().v4());
  return database.transaction((txn)async{
    if(!active())throw StateError('Workspace unavailable.');
    final records=await txn.query('matters');
    final matches=records.where((r)=>officeCnr(r)==input.cnr).toList();
    if(matches.length>1)throw const FormatException('Multiple office matters already have this CNR. Resolve duplicate records first.');
    if(matches.length==1)return matches.single;
    final possible=records.any((r)=>_normalized(r['court']?.toString()??'')==_normalized(input.court)&&
      _normalized(r['number']?.toString()??'')==_normalized(input.number));
    if(possible)throw const FormatException('An office matter with this court and case number already exists. Link it instead of creating a duplicate.');
    await txn.insert('matters',row);
    if(!active())throw StateError('Workspace changed. Import rolled back.');
    return row;
  });
}
Future<OfficeRow> attachReviewedCnr(Database database,String cnr,String id,bool Function() active)async{
  if(!RegExp(r'^[A-Z]{4}[0-9]{12}$').hasMatch(cnr))throw const FormatException('Invalid CNR.');
  if(!active())throw StateError('Workspace unavailable.');
  return database.transaction((txn)async{
    if(!active())throw StateError('Workspace unavailable.');
    final rows=await txn.query('matters');
    if(rows.any((r)=>r['id']!=id&&officeCnr(r)==cnr))throw const FormatException('CNR is already assigned to another matter.');
    final matches=rows.where((r)=>r['id']==id).toList();
    if(matches.length!=1)throw const FormatException('Office matter not found.');
    final old=matches.single;
    final existing=officeCnr(old);
    if(existing.isNotEmpty&&existing!=cnr)throw const FormatException('This matter already has a different CNR. Correct it in the matter record first.');
    if(existing==cnr)return old;
    final record=RevenueRecord.decode(old['notes']?.toString()??'',old['status']?.toString()??'');
    final notes=RevenueRecord(notes:record.notes,lifecycle:record.lifecycle,connections:record.connections,
      fields:{...record.fields,'cnr':cnr}).encode();
    if(await txn.update('matters',{'notes':notes},where:'id=? AND notes IS ? AND status IS ?',
      whereArgs:[id,old['notes'],old['status']])!=1)throw StateError('Matter changed.');
    if(!active())throw StateError('Workspace changed. Link rolled back.');
    return {...old,'notes':notes};
  });
}
class RegisterCourtMatter extends StatefulWidget{
  const RegisterCourtMatter({super.key,required this.cnr,required this.database,required this.isCurrent});
  final String cnr;
  final Database database;
  final bool Function() isCurrent;
  @override State<RegisterCourtMatter> createState()=>_RegisterState();
}
class _RegisterState extends State<RegisterCourtMatter>{
  final number=TextEditingController(),title=TextEditingController(),court=TextEditingController(),
    client=TextEditingController(),stage=TextEditingController();
  String? status;
  String next='',message='';
  bool reviewed=false,busy=false;
  bool get active=>mounted&&widget.isCurrent();
  @override void dispose(){
    for(final c in [number,title,court,client,stage]){c.dispose();}
    super.dispose();
  }
  Future<void> save()async{
    if(!active||busy||!reviewed||status==null)return;
    setState(()=>busy=true);
    try{
      final row=await registerReviewedCase(widget.database,ReviewedCourtCase(cnr:widget.cnr,number:number.text,
        title:title.text,court:court.text,client:client.text,stage:stage.text,status:status!,nextDate:next),()=>active);
      if(active)Navigator.pop(context,row);
    }on FormatException catch(e){if(active)setState(()=>message=e.message);}
    catch(_){if(active)setState(()=>message='Case could not be registered; existing records retained.');}
    finally{if(active)setState(()=>busy=false);}
  }
  @override Widget build(BuildContext context)=>PopScope(canPop:!busy,child:Scaffold(
    appBar:AppBar(title:const Text('Register imported court case')),
    body:ListView(padding:const EdgeInsets.all(16),children:[
      Text(widget.cnr,style:Theme.of(context).textTheme.titleLarge),
      const Text('Use the official eCourts case details. No paid API is needed. The imported CNR alone does not verify the other fields.'),
      for(final e in {'Case number':number,'Parties / case title':title,'Court / establishment':court,'Your client (optional)':client,'Current stage (optional)':stage}.entries)
        Padding(padding:const EdgeInsets.only(top:12),child:TextField(controller:e.value,enabled:!busy,maxLength:300,
          onChanged:(_)=>setState(()=>reviewed=false),decoration:InputDecoration(labelText:e.key))),
      DropdownButtonFormField<String>(initialValue:status,decoration:const InputDecoration(labelText:'Verified status'),
        items:const [DropdownMenuItem(value:'Pending',child:Text('Pending')),DropdownMenuItem(value:'Disposed',child:Text('Disposed')),
          DropdownMenuItem(value:'Archived',child:Text('Archived locally'))],
        onChanged:busy?null:(v)=>setState((){status=v;reviewed=false;})),
      ListTile(title:Text(next.isEmpty?'Next hearing: not entered':'Next hearing: '+printedDate(next)),trailing:const Icon(Icons.calendar_month),
        onTap:busy?null:()async{
          final d=await showDatePicker(context:context,initialDate:DateTime.tryParse(next)??DateTime.now(),
            firstDate:DateTime(1900),lastDate:DateTime(2200,12,31));
          if(d!=null&&active)setState((){next=d.toIso8601String().split('T').first;reviewed=false;});
        }),
      if(next.isNotEmpty)TextButton(onPressed:busy?null:()=>setState((){next='';reviewed=false;}),child:const Text('Clear next hearing')),
      CheckboxListTile(value:reviewed,onChanged:busy?null:(v)=>setState(()=>reviewed=v??false),
        title:const Text('I verified these details against the official case record.')),
      if(message.isNotEmpty)Text(message),
      if(busy)const LinearProgressIndicator(),
      FilledButton.icon(onPressed:busy||!reviewed||status==null?null:save,icon:const Icon(Icons.save_outlined),label:const Text('Register office matter')),
    ])));
}
"""

TEST=r"""import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:adv_sahil_os/court_companion.dart';
import 'package:adv_sahil_os/revenue_record.dart';
void main(){
  test('reviewed CNR registration and linking preserve office records',()async{
    sqfliteFfiInit();
    final db=await databaseFactoryFfiNoIsolate.openDatabase(inMemoryDatabasePath);
    try{
      await db.execute('CREATE TABLE matters(id TEXT PRIMARY KEY, number TEXT,title TEXT,court TEXT,client TEXT,stage TEXT,status TEXT,next_date TEXT,notes TEXT)');
      const input=ReviewedCourtCase(cnr:'MHNS010012342026',number:'RCS 1/2026',title:'A v B',court:'Civil Court',status:'Pending',nextDate:'20/12/2026');
      final first=await registerReviewedCase(db,input,()=>true);
      final second=await registerReviewedCase(db,input,()=>true);
      expect(second['id'],first['id']);
      expect(first['next_date'],'2026-12-20');
      expect(officeCnr(first),input.cnr);
      final other={'id':'m2','number':'RCS 2/2026','court':'Civil Court','status':'Pending','notes':const RevenueRecord(
        notes:'Private original notes',lifecycle:'Active',fields:{'gat':'125/2'},connections:{'m3'}).encode()};
      await db.insert('matters',other);
      await expectLater(attachReviewedCnr(db,input.cnr,'m2',()=>true),throwsFormatException);
      final linked=await attachReviewedCnr(db,'MHNS010012352026','m2',()=>true);
      final record=RevenueRecord.decode(linked['notes'] as String,'Pending');
      expect(record.notes,'Private original notes');
      expect(record.fields['gat'],'125/2');
      expect(record.connections,{'m3'});
      expect(await db.query('matters'),hasLength(2));
    }finally{await db.close();}
  });
}
"""

METHOD=r"""  Future<void> registerMatter(CourtWatch savedCase)async{
    if(busy||!active)return;
    try{
      final matches=officeMatters.where((r)=>officeCnr(r)==savedCase.cnr).toList();
      if(matches.length>1){message('Multiple matters have this CNR. Resolve duplicates first.');return;}
      final row=matches.length==1?matches.single:await Navigator.push<Map<String,Object?>>(context,MaterialPageRoute(
        builder:(_)=>RegisterCourtMatter(cnr:savedCase.cnr,database:widget.database,isCurrent:widget.isCurrent)));
      if(row==null||!active)return;
      setState(()=>officeMatters=[...officeMatters.where((r)=>r['id']!=row['id']),row]);
      await persist([for(final r in saved)r.cnr==savedCase.cnr?CourtWatch(r.cnr,
        title:r.title.isEmpty?(row['title']?.toString()??''):r.title,matterId:row['id'].toString()):r]);
      message('Office matter linked. Open it for diary, documents and drafting.');
    }catch(_){message('Link could not be saved. Any registered matter remains in the case library.');}
  }

"""

def once(s,a,b):
    if s.count(a)!=1:raise SystemExit('Unexpected companion anchor: '+a[:100])
    return s.replace(a,b,1)

def apply(root):
    f=root/'lib/court_finder.dart'
    s=f.read_text(encoding='utf-8')
    s=once(s,"import 'court_data.dart';","import 'court_data.dart';\nimport 'court_companion.dart';\nimport 'package:sqflite/sqflite.dart';")
    s=once(s,"required this.isCurrent,required this.searchOfficial,required this.openMatter});","required this.isCurrent,required this.searchOfficial,required this.openMatter,required this.database});\n  final Database database;")
    s=once(s,"  List<CourtWatch> saved=[];","  List<CourtWatch> saved=[];\n  late List<Map<String,Object?>> officeMatters;")
    s=once(s,"    super.initState();\n    saved=","    super.initState();\n    officeMatters=List.of(widget.matters);\n    saved=")
    s=once(s,"  Future<void> link(CourtWatch row)async{",METHOD+"  Future<void> link(CourtWatch row)async{")
    s=once(s,"final options={'':'Unlink',for(final m in widget.matters)m['id'].toString()","final options={'':'Unlink',for(final m in officeMatters)m['id'].toString()")
    s=once(s,"final byId={for(final m in widget.matters)","final byId={for(final m in officeMatters)")
    s=once(s,"    try{await persist([for(final r in saved)r.cnr==row.cnr?CourtWatch(r.cnr,title:r.title,matterId:chosen.isEmpty?null:chosen):r]);}\n    catch(_){message('Could not link matter.');}","""    try{
      if(chosen.isNotEmpty){
        final linked=await attachReviewedCnr(widget.database,row.cnr,chosen,()=>active);
        if(!active)return;
        setState(()=>officeMatters=[...officeMatters.where((r)=>r['id']!=linked['id']),linked]);
      }
      await persist([for(final r in saved)r.cnr==row.cnr?CourtWatch(r.cnr,title:r.title,matterId:chosen.isEmpty?null:chosen):r]);
      if(chosen.isEmpty)message('Watchlist link removed; the verified CNR remains in the office record.');
    }on FormatException catch(e){message(e.message);}
    catch(_){message('Could not link matter.');}""")
    s=once(s,"          FilledButton.icon(onPressed:busy?null:()=>providerPage(normalizeCnr(input.text)),icon:const Icon(Icons.cloud_download_outlined),\n            label:const Text('Direct court data / API search')),\n          const Text('Native court records require your eCourtsIndia Partner API key. The official browser below is the free alternative.'),","""          if(Platform.isAndroid)FilledButton.icon(onPressed:busy?null:()=>openOfficialApp(normalizeCnr(input.text)),icon:const Icon(Icons.account_balance_outlined),
            label:const Text('Open official eCourts Services')),
          const Text('Free workflow: use official search and refresh, export My Cases, then import and register office matters here. Automatic live synchronization is not available.'),""")
    s=once(s,"          const Text('Live details are shown by the official court service, not fetched by an automatic API.'),","""          const Text('Official search remains the primary free workflow.'),
          ExpansionTile(title:const Text('Optional third-party data service'),children:[
            TextButton(onPressed:busy?null:()=>providerPage(normalizeCnr(input.text)),child:const Text('Open optional paid API (not required)')),
          ]),""")
    s=once(s,"            TextButton.icon(onPressed:busy?null:()=>providerPage(r.cnr),icon:const Icon(Icons.cloud_outlined),label:const Text('Court data / saved history')),","""            if(!byId.containsKey(r.matterId))FilledButton.tonalIcon(onPressed:busy?null:()=>registerMatter(r),icon:const Icon(Icons.add_link),label:const Text('Register office matter')),
            TextButton(onPressed:busy?null:()=>providerPage(r.cnr),child:const Text('Optional API history')),""")
    f.write_text(s,encoding='utf-8')
    f=root/'lib/main.dart'
    s=f.read_text(encoding='utf-8')
    s=once(s,"owner:expectedOwner,prefs:prefs,matters:rows,isCurrent:guard,","owner:expectedOwner,prefs:prefs,matters:rows,isCurrent:guard,database:db,")
    f.write_text(s,encoding='utf-8')
    (root/'lib/court_companion.dart').write_text(DART,encoding='utf-8')
    (root/'test/court_companion_test.dart').write_text(TEST,encoding='utf-8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    apply(parser.parse_args().source)
