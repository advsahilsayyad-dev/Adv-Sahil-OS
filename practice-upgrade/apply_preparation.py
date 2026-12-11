"""Integrated preparation, evidence and independent deadlines."""
from pathlib import Path
import argparse

DART=r"""import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';
import 'revenue_record.dart';
import 'ui.dart';

const preparationKey='prep_plan_v1';
const preparationChecks=[
  'Client instructions and relief confirmed',
  'Jurisdiction and maintainability reviewed',
  'Limitation and relevant dates verified',
  'Original documents and exhibits checked',
  'Opposite party submissions reviewed',
  'Arguments / filing papers prepared',
];
typedef PrepRow=Map<String,Object?>;
String prepText(PrepRow row,String key)=>row[key]?.toString()??'';
String prepDay(DateTime d)=>d.toIso8601String().split('T').first;
DateTime? prepDate(String s){
  if(!RegExp(r'^\d{4}-\d{2}-\d{2}$').hasMatch(s))return null;
  final d=DateTime.tryParse(s);
  return d!=null&&prepDay(d)==s?d:null;
}
class PrepItem{
  const PrepItem(this.id,this.kind,this.text,{this.date='',this.reference='',this.done=false});
  final String id,kind,text,date,reference;
  final bool done;
  PrepItem completed(bool v)=>PrepItem(id,kind,text,date:date,reference:reference,done:v);
  Map<String,Object?> json()=>{'id':id,'kind':kind,'text':text,'date':date,'reference':reference,'done':done};
  factory PrepItem.parse(Map<String,dynamic> j){
    final item=PrepItem(j['id'] as String,j['kind'] as String,j['text'] as String,date:j['date'] as String,reference:j['reference'] as String,done:j['done'] as bool);
    if(item.id.isEmpty||!['action','fact','evidence'].contains(item.kind)||item.text.trim().isEmpty||
      item.text.length>400||item.reference.length>300||
      (item.kind!='evidence'&&prepDate(item.date)==null))throw const FormatException('Invalid preparation entry');
    return item;
  }
}
class Preparation{
  const Preparation({this.checks=const {},this.items=const [],this.objective='',this.strategy=''});
  final Set<int> checks;
  final List<PrepItem> items;
  final String objective,strategy;
  static Preparation decode(String raw){
    if(raw.isEmpty)return const Preparation();
    final j=jsonDecode(raw);
    if(j is! Map<String,dynamic>||j['v']!=1)throw const FormatException('Unsupported preparation data');
    final p=Preparation(checks:(j['checks'] as List).cast<int>().toSet(),
      items:(j['items'] as List).map((x)=>PrepItem.parse(x as Map<String,dynamic>)).toList(),
      objective:j['objective'] as String,strategy:j['strategy'] as String);
    p.encode();return p;
  }
  String encode(){
    if(checks.any((i)=>i<0||i>=preparationChecks.length)||items.length>30||
      items.map((i)=>i.id).toSet().length!=items.length||objective.length>500||strategy.length>1500){
      throw const FormatException('Preparation limits exceeded');
    }
    for(final i in items){PrepItem.parse(Map<String,dynamic>.from(i.json()));}
    final raw=jsonEncode({'v':1,'checks':checks.toList()..sort(),'items':items.map((i)=>i.json()).toList(),'objective':objective,'strategy':strategy});
    if(raw.length>10000)throw const FormatException('Preparation too large. Shorten entries.');
    return raw;
  }
}
Preparation preparationOf(PrepRow r)=>Preparation.decode(RevenueRecord.decode(prepText(r,'notes'),prepText(r,'status')).fields[preparationKey]??'');
String preparationNotes(PrepRow r,Preparation p){
  preparationOf(r);
  final old=RevenueRecord.decode(prepText(r,'notes'),prepText(r,'status'));
  return RevenueRecord(notes:old.notes,lifecycle:old.lifecycle,connections:old.connections,
    fields:{...old.fields,preparationKey:p.encode()}).encode();
}
Future<bool> savePreparation(Database db,PrepRow r,Preparation p,bool Function() active)async{
  if(!active())return false;
  final notes=preparationNotes(r,p);
  return db.transaction((txn)async{
    if(!active())return false;
    final changed=await txn.update('matters',{'notes':notes},where:'id=? AND notes IS ? AND status IS ?',whereArgs:[r['id'],r['notes'],r['status']]);
    if(!active())throw StateError('Session changed');
    return changed==1;
  });
}
class PrepDue{
  const PrepDue(this.row,this.item);
  final PrepRow row;
  final PrepItem item;
}
List<PrepDue> preparationDue(Iterable<PrepRow> rows,DateTime now,{int horizon=7}){
  final end=prepDay(DateTime(now.year,now.month,now.day+horizon));
  final due=<PrepDue>[];
  for(final r in rows){
    if(r['status']!='Pending')continue;
    try{
      for(final i in preparationOf(r).items){
        if(i.kind=='action'&&!i.done&&i.date.compareTo(end)<=0)due.add(PrepDue(r,i));
      }
    }catch(_){/* Keep invalid stored data unchanged. */}
  }
  return due..sort((a,b)=>a.item.date.compareTo(b.item.date));
}
String counselBrief(PrepRow r,Preparation p,List<PrepRow> hearings,List<PrepRow> documents){
  final b=StringBuffer('PRIVATE COUNSEL BRIEF — REVIEW BEFORE USE\n');
  for(final k in ['number','title','court','client','stage','next_date']){b.writeln(k.replaceAll('_',' ')+': '+prepText(r,k));}
  b.writeln('\nRELIEF SOUGHT / OBJECTIVE\n'+p.objective+'\n\nISSUES, ARGUMENTS AND COUNTERPOINTS\n'+p.strategy);
  b.writeln('\nPREPARATION CHECKLIST');
  for(var i=0;i<preparationChecks.length;i++){b.writeln((p.checks.contains(i)?'[x] ':'[ ] ')+preparationChecks[i]);}
  for(final kind in ['action','fact','evidence']){
    b.writeln('\n'+{'action':'INDEPENDENT ACTIONS / DEADLINES','fact':'FACTUAL CHRONOLOGY','evidence':'ISSUE / EVIDENCE MAP'}[kind]!);
    final list=p.items.where((i)=>i.kind==kind).toList()..sort((a,b)=>a.date.compareTo(b.date));
    for(final i in list){b.writeln([if(kind=='action')i.done?'Done':'Open',i.date,i.text,i.reference].where((s)=>s.isNotEmpty).join(' | '));}
  }
  b.writeln('\nRECORDED ROZNAMA (LATEST 20)');
  for(final h in hearings.take(20)){b.writeln([prepText(h,'hearing_date'),prepText(h,'proceedings'),'Next: '+prepText(h,'next_date')].join(' | '));}
  b.writeln('\nLINKED DOCUMENT TITLES');
  for(final d in documents){b.writeln(prepText(d,'title'));}
  b.writeln('\nPrivate notes are not verified court findings. Check original evidence, dates and authorities.');
  return b.toString();
}

class PreparationOverview extends StatelessWidget{
  const PreparationOverview({super.key,required this.rows,required this.onOpen});
  final List<PrepRow> rows;
  final ValueChanged<PrepRow>? onOpen;
  @override Widget build(BuildContext context){
    final due=preparationDue(rows,DateTime.now());
    if(due.isEmpty)return const SizedBox.shrink();
    return Padding(padding:const EdgeInsets.only(top:12),child:GlassPanel(
      padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        Text('Preparation deadlines',style:Theme.of(context).textTheme.titleMedium),
        Text(due.length.toString()+' open actions due within 7 days or overdue'),
        for(final d in due.take(5))ListTile(contentPadding:EdgeInsets.zero,
          leading:Icon(Icons.flag_outlined,color:d.item.date.compareTo(prepDay(DateTime.now()))<=0?Theme.of(context).colorScheme.error:null),
          title:Text(d.item.text,maxLines:2,overflow:TextOverflow.ellipsis),subtitle:Text(prepText(d.row,'number')+' · '+d.item.date),
          onTap:onOpen==null?null:()=>onOpen!(d.row)),
        if(due.length>5)const Text('Open Preparation desk for the full list.'),
      ])));
  }
}
class PreparationDesk extends StatefulWidget{
  const PreparationDesk({super.key,required this.database,required this.isCurrent});
  final Database database;
  final bool Function() isCurrent;
  @override State<PreparationDesk> createState()=>_PreparationDeskState();
}
class _PreparationDeskState extends State<PreparationDesk>{
  List<PrepRow> rows=[];
  bool loading=true;
  String? error;
  @override void initState(){super.initState();load();}
  Future<void> load()async{
    try{
      final result=await widget.database.query('matters');
      if(mounted&&widget.isCurrent())setState((){rows=result;loading=false;error=null;});
    }catch(_){if(mounted)setState((){loading=false;error='Could not load case actions.';});}
  }
  @override Widget build(BuildContext context){
    final due=preparationDue(rows,DateTime.now(),horizon:30);
    return Scaffold(appBar:AppBar(title:const Text('Preparation desk')),body:WorkspaceBackground(
      child:loading?const Center(child:CircularProgressIndicator()):ListView(padding:const EdgeInsets.all(16),children:[
        Text('Next 30 days · '+due.length.toString()+' open actions',style:Theme.of(context).textTheme.titleLarge),
        const Text('Filing, client and evidence follow-ups. Adjournment does not change these dates.'),
        if(error!=null)Text(error!),
        if(due.isEmpty)const Text('No dated preparation actions. Add them inside a matter.'),
        for(final d in due)Card(child:ListTile(title:Text(d.item.text),subtitle:Text([prepText(d.row,'number'),d.item.date].join(' · ')),
          leading:const Icon(Icons.event_note_outlined),onTap:()async{
            if(!widget.isCurrent())return;
            await Navigator.push(context,MaterialPageRoute(builder:(_)=>CasePreparationPage(database:widget.database,row:d.row,isCurrent:widget.isCurrent)));
            if(mounted)await load();
          })),
      ])));
  }
}
class CasePreparationPage extends StatefulWidget{
  const CasePreparationPage({super.key,required this.database,required this.row,required this.isCurrent});
  final Database database;
  final PrepRow row;
  final bool Function() isCurrent;
  @override State<CasePreparationPage> createState()=>_CasePreparationState();
}
class _CasePreparationState extends State<CasePreparationPage>{
  late PrepRow row;
  final checks=<int>{},items=<PrepItem>[];
  final objective=TextEditingController(),strategy=TextEditingController();
  bool busy=false,dirty=false;
  String? error;
  bool get active=>mounted&&widget.isCurrent();
  @override void initState(){
    super.initState();row=widget.row;
    try{final p=preparationOf(row);checks.addAll(p.checks);items.addAll(p.items);objective.text=p.objective;strategy.text=p.strategy;}
    catch(_){error='Existing preparation data cannot be decoded and will not be overwritten.';}
  }
  @override void dispose(){objective.dispose();strategy.dispose();super.dispose();}
  Preparation snapshot()=>Preparation(checks:Set.of(checks),items:List.of(items),objective:objective.text.trim(),strategy:strategy.text.trim());
  void message(String s){if(active)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(s)));}
  Future<void> save()async{
    if(!active||busy||error!=null)return;
    setState(()=>busy=true);
    try{
      final p=snapshot(),notes=preparationNotes(row,snapshot());
      final ok=await savePreparation(widget.database,row,p,()=>active);
      if(!active)return;
      if(!ok){message('Case changed. Copy your unsaved brief and reopen the matter.');return;}
      setState((){row={...row,'notes':notes};dirty=false;});
      message('Preparation saved.');
    }on FormatException catch(e){message(e.message);}
    catch(_){message('Preparation could not be saved.');}
    finally{if(active)setState(()=>busy=false);}
  }
  Future<void> editItem(String kind,[PrepItem? old])async{
    if(!active||busy)return;
    if(old==null&&items.length>=30){message('Maximum 30 preparation entries per case.');return;}
    final text=TextEditingController(text:old?.text??''),ref=TextEditingController(text:old?.reference??'');
    var date=old?.date??'';
    final result=await showDialog<PrepItem>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,update)=>AlertDialog(
      title:Text({'action':'Action / deadline','fact':'Chronology event','evidence':'Issue and evidence'}[kind]!),
      content:SizedBox(width:480,child:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
        TextField(controller:text,maxLength:400,maxLines:3,onChanged:(_)=>update((){}),decoration:InputDecoration(labelText:kind=='evidence'?'Issue / fact to establish':kind=='fact'?'What happened':'Action required')),
        TextField(controller:ref,maxLength:300,maxLines:2,decoration:InputDecoration(labelText:kind=='evidence'?'Exhibit / page / gap in proof':'Source / person / document')),
        if(kind!='evidence')ListTile(title:Text(date.isEmpty?'Choose date':date),trailing:const Icon(Icons.calendar_month),onTap:()async{
          final d=await showDatePicker(context:ctx,initialDate:prepDate(date)??DateTime.now(),firstDate:DateTime(1900),lastDate:DateTime(2200,12,31));
          if(d!=null&&ctx.mounted)update(()=>date=prepDay(d));
        }),
      ]))),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),
        FilledButton(onPressed:text.text.trim().isEmpty||(kind!='evidence'&&date.isEmpty)?null:()=>Navigator.pop(ctx,PrepItem(
          old?.id??const Uuid().v4(),kind,text.text.trim(),date:date,reference:ref.text.trim(),done:old?.done??false)),child:const Text('Keep entry'))],
    )));
    text.dispose();ref.dispose();
    if(result==null||!active)return;
    setState((){items.removeWhere((i)=>i.id==result.id);items.add(result);dirty=true;});
  }
  Future<void> remove(PrepItem item)async{
    final yes=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Remove preparation entry?'),content:Text(item.text),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Remove'))]));
    if(yes==true&&active)setState((){items.removeWhere((i)=>i.id==item.id);dirty=true;});
  }
  Future<void> brief()async{
    if(!active||busy)return;
    setState(()=>busy=true);
    try{
      final h=await widget.database.query('hearings',where:'matter_id=?',whereArgs:[row['id']],orderBy:'hearing_date DESC',limit:20);
      final docs=await widget.database.query('case_documents',columns:['title'],where:'matter_id=?',whereArgs:[row['id']],limit:100);
      if(!active)return;
      final value=counselBrief(row,snapshot(),h,docs);
      await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(
        title:const Text('Review private counsel brief'),
        content:SizedBox(width:650,child:SingleChildScrollView(child:SelectableText(value))),
        actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close')),
          FilledButton(onPressed:()async{
            if(!active)return;
            await Clipboard.setData(ClipboardData(text:value));
            if(ctx.mounted)Navigator.pop(ctx);
            message('Brief copied. Paste into a trusted draft; clipboard is not private storage.');
          },child:const Text('Copy reviewed brief'))]));
    }catch(_){message('Brief could not be generated.');}
    finally{if(active)setState(()=>busy=false);}
  }
  Widget group(String kind,String title){
    final list=items.where((i)=>i.kind==kind).toList()..sort((a,b)=>a.date.compareTo(b.date));
    return GlassPanel(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
      Row(children:[Expanded(child:Text(title,style:Theme.of(context).textTheme.titleMedium)),IconButton(onPressed:busy?null:()=>editItem(kind),icon:const Icon(Icons.add_circle_outline),tooltip:'Add '+kind)]),
      if(list.isEmpty)const Text('No entries yet.'),
      for(final i in list)ListTile(contentPadding:EdgeInsets.zero,
        leading:kind=='action'?Checkbox(value:i.done,onChanged:busy?null:(v)=>setState((){items[items.indexWhere((x)=>x.id==i.id)]=i.completed(v??false);dirty=true;})):Icon(kind=='fact'?Icons.timeline:Icons.fact_check_outlined),
        title:Text(i.text),subtitle:Text([i.date,i.reference].where((s)=>s.isNotEmpty).join(' · ')),
        onTap:busy?null:()=>editItem(kind,i),trailing:IconButton(onPressed:busy?null:()=>remove(i),icon:const Icon(Icons.delete_outline),tooltip:'Remove entry')),
    ]));
  }
  @override Widget build(BuildContext context){
    return PopScope(canPop:!busy&&!dirty,onPopInvokedWithResult:(didPop,_)async{
      if(didPop||busy||!dirty)return;
      final yes=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Discard unsaved preparation edits?'),
        actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Keep editing')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Discard'))]));
      if(yes==true&&active){setState(()=>dirty=false);WidgetsBinding.instance.addPostFrameCallback((_){if(active)Navigator.pop(context);});}
    },child:Scaffold(appBar:AppBar(title:const Text('Case preparation'),actions:[
      IconButton(onPressed:busy||error!=null?null:brief,icon:const Icon(Icons.description_outlined),tooltip:'Review counsel brief')]),
      body:WorkspaceBackground(child:error!=null?Center(child:Text(error!)):ListView(padding:const EdgeInsets.all(16),children:[
        Text(prepText(row,'number'),style:Theme.of(context).textTheme.titleLarge),Text(prepText(row,'title')),const SizedBox(height:12),
        GlassPanel(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
          Text('Preparation readiness · '+checks.length.toString()+'/'+preparationChecks.length.toString(),style:Theme.of(context).textTheme.titleMedium),
          const SizedBox(height:8),LinearProgressIndicator(value:checks.length/preparationChecks.length),
          for(var i=0;i<preparationChecks.length;i++)CheckboxListTile(contentPadding:EdgeInsets.zero,title:Text(preparationChecks[i]),value:checks.contains(i),
            onChanged:busy?null:(v)=>setState((){if(v==true){checks.add(i);}else{checks.remove(i);}dirty=true;})),
          const Text('Your own checklist, not a legal readiness certification.'),
        ])),const SizedBox(height:12),
        TextField(controller:objective,enabled:!busy,maxLength:500,maxLines:3,onChanged:(_)=>setState(()=>dirty=true),decoration:const InputDecoration(labelText:'Relief sought / client objective')),
        TextField(controller:strategy,enabled:!busy,maxLength:1500,maxLines:5,onChanged:(_)=>setState(()=>dirty=true),decoration:const InputDecoration(labelText:'Issues, arguments and counterpoints')),
        group('action','Independent actions & deadlines'),const SizedBox(height:12),
        group('fact','Factual chronology'),const SizedBox(height:12),
        group('evidence','Evidence / issue matrix'),const SizedBox(height:12),
        OutlinedButton.icon(onPressed:busy?null:brief,icon:const Icon(Icons.description_outlined),label:const Text('Generate counsel brief')),
        const Text('Dates are manually entered. Verify applicable limitation and court orders.'),
      ])),
      bottomNavigationBar:SafeArea(top:false,child:Padding(padding:const EdgeInsets.all(12),child:FilledButton.icon(
        onPressed:busy||error!=null||!dirty?null:save,icon:const Icon(Icons.save_outlined),label:Text(busy?'Working…':dirty?'Save preparation':'Preparation saved')))),
    ));
  }
}
"""

TEST=r"""import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:adv_sahil_os/revenue_record.dart';
import 'package:adv_sahil_os/case_preparation.dart';
void main(){
  const plan=Preparation(checks:{0},items:[PrepItem('a','action','File reply',date:'2026-12-15'),PrepItem('b','fact','Order served',date:'2026-12-01',reference:'Page 3')],objective:'स्थगिती');
  final base=<String,Object?>{'id':'m1','number':'RTS 1','status':'Pending','notes':const RevenueRecord(notes:'private',lifecycle:'Active',fields:{'gat':'125/2','watch_stay':'example'},connections:{'m2'}).encode()};
  test('preparation retains existing relief and connected matters',(){
    final row={...base,'notes':preparationNotes(base,plan)};
    expect(preparationOf(row).objective,'स्थगिती');
    final record=RevenueRecord.decode(row['notes'] as String,'Pending');
    expect(record.notes,'private');
    expect(record.fields['watch_stay'],'example');
    expect(record.connections,{'m2'});
    expect(preparationDue([row],DateTime(2026,12,12)).single.item.id,'a');
    expect(preparationDue([{...row,'status':'Disposed'}],DateTime(2026,12,12)),isEmpty);
    expect(counselBrief(row,plan,[],[]),contains('Page 3'));
    expect(prepDate('2026-02-30'),isNull);
  });
  test('optimistic save does not overwrite concurrent notes',()async{
    sqfliteFfiInit();
    final db=await databaseFactoryFfiNoIsolate.openDatabase(inMemoryDatabasePath);
    try{
      await db.execute('CREATE TABLE matters(id TEXT PRIMARY KEY,number TEXT,status TEXT,notes TEXT)');
      await db.insert('matters',base);
      expect(await savePreparation(db,base,plan,()=>true),isTrue);
      final saved=(await db.query('matters')).single;
      expect(preparationOf(saved).checks,{0});
      expect(await savePreparation(db,base,const Preparation(),()=>true),isFalse);
      expect((await db.query('matters')).single,saved);
    }finally{await db.close();}
  });
}
"""

def once(s,a,b):
    if s.count(a)!=1:raise SystemExit('Unexpected preparation anchor: '+a[:110])
    return s.replace(a,b,1)

def apply(root):
    model=root/'lib/revenue_record.dart'
    s=model.read_text(encoding='utf-8')
    s=once(s,"const revenueLabels = <String, String>{","const revenueLabels = <String, String>{\n  'prep_plan_v1': 'Case preparation data',\n  'cnr': 'Court CNR number',")
    model.write_text(s,encoding='utf-8')
    main=root/'lib/main.dart'
    s=main.read_text(encoding='utf-8')
    s=once(s,"import 'court_finder.dart';","import 'court_finder.dart';\nimport 'case_preparation.dart';")
    s=once(s,"                    if (entry.key != 'client_phone' && !reliefLabels.containsKey(entry.key))","                    if (entry.key != 'client_phone' && entry.key != preparationKey && !reliefLabels.containsKey(entry.key))")
    s=once(s,"          DeskAction('New case','Register civil, criminal or revenue matter',Icons.add,blocked?null:()=>edit()),","          DeskAction('New case','Register civil, criminal or revenue matter',Icons.add,blocked?null:()=>edit()),\n          DeskAction('Preparation desk','Case deadlines, evidence and counsel briefs',Icons.fact_check_outlined,blocked?null:preparationDesk),")
    s=once(s,"  Future<void> courtFinder() async {","""  Future<void> preparationDesk() async {
    if(editing||syncing||leaving||privacyLocked.value)return;
    final guard=currentSessionGuard();
    editing=true;
    try{
      await Navigator.push(context,MaterialPageRoute(builder:(_)=>PreparationDesk(database:db,isCurrent:guard)));
      if(mounted)await refresh();
    }finally{
      editing=false;
      if(mounted)autoSync();
    }
  }

  Future<void> courtFinder() async {""")
    s=once(s,"                  if(!reliefLabels.containsKey(e.key)&&(record.fields[e.key]??'').isNotEmpty)","                  if(e.key!=preparationKey&&!reliefLabels.containsKey(e.key)&&(record.fields[e.key]??'').isNotEmpty)")
    s=once(s,"              FilledButton.icon(onPressed:hearing,icon:const Icon(Icons.event_note),label:const Text('Record hearing')),","""              FilledButton.icon(onPressed:hearing,icon:const Icon(Icons.event_note),label:const Text('Record hearing')),
              OutlinedButton.icon(onPressed:()async{
                if(privacyLocked.value)return;
                await Navigator.push(context,MaterialPageRoute(builder:(_)=>CasePreparationPage(database:db,row:m,isCurrent:currentSessionGuard())));
                if(mounted)await load();
              },icon:const Icon(Icons.fact_check_outlined),label:const Text('Prepare case')),""")
    main.write_text(s,encoding='utf-8')
    ui=root/'lib/workspace_v2.dart'
    s=ui.read_text(encoding='utf-8')
    s=once(s,"import 'revenue_record.dart';","import 'revenue_record.dart';\nimport 'case_preparation.dart';")
    s=once(s,"          const SizedBox(height:12),ReliefOverview(rows:rows,onOpen:blocked?null:onOpen),","          const SizedBox(height:12),ReliefOverview(rows:rows,onOpen:blocked?null:onOpen),\n          PreparationOverview(rows:rows,onOpen:blocked?null:onOpen),")
    ui.write_text(s,encoding='utf-8')
    (root/'lib/case_preparation.dart').write_text(DART,encoding='utf-8')
    (root/'test/case_preparation_test.dart').write_text(TEST,encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    apply(p.parse_args().source)
