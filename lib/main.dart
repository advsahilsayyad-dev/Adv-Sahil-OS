import 'dart:io';
import 'dart:async';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:sqflite/sqflite.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:path/path.dart' as p;
import 'package:uuid/uuid.dart';

late Database db;
const uuid = Uuid();
String day(DateTime d) => d.toIso8601String().substring(0,10);
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  if (Platform.isWindows) { sqfliteFfiInit(); databaseFactory = databaseFactoryFfi; }
  runApp(const App());
}
Future<void> openOwnerDb(String owner) async {
  db = await openDatabase(p.join(await getDatabasesPath(),'adv_sahil_$owner.db'),version:2,onUpgrade:(d,old,v) async {if(old<2)await d.execute('CREATE TABLE sync_base(id TEXT PRIMARY KEY, snapshot TEXT NOT NULL)');},onConfigure:(d)=>d.execute('PRAGMA foreign_keys=ON'),onCreate:(d,v) async {
    await d.execute('CREATE TABLE matters(id TEXT PRIMARY KEY, court TEXT NOT NULL, number TEXT NOT NULL, title TEXT NOT NULL, client TEXT NOT NULL, stage TEXT NOT NULL, next_date TEXT, status TEXT NOT NULL, notes TEXT NOT NULL)');
    await d.execute('CREATE TABLE hearings(id TEXT PRIMARY KEY, matter_id TEXT NOT NULL REFERENCES matters(id), hearing_date TEXT NOT NULL, proceedings TEXT NOT NULL, next_date TEXT, stage TEXT NOT NULL)');
    await d.execute('CREATE INDEX matter_date ON matters(next_date)');
    await d.execute('CREATE TABLE sync_base(id TEXT PRIMARY KEY, snapshot TEXT NOT NULL)');
  });
}
const cloudUrl='https://hmbcpykqcvsgsbqsopjj.supabase.co';
const publicKey='sb_publishable_OhOz3WJm-n2Zq8mU5Dstfw_5dVSYZnw';
String? token;
String? refreshToken;
DateTime? expiresAt;
Future<void> renewSession() async {if(refreshToken==null||expiresAt==null||DateTime.now().isBefore(expiresAt!.subtract(const Duration(minutes:2))))return;final result=await request("POST","/auth/v1/token?grant_type=refresh_token",auth:false,body:{"refresh_token":refreshToken});setSession(result);}
void setSession(dynamic result){token=result["access_token"] as String;refreshToken=result["refresh_token"] as String;expiresAt=DateTime.now().add(Duration(seconds:(result["expires_in"] as num?)?.toInt()??3600));}
String? owner;
Future<dynamic> request(String method,String path,{Object? body,bool auth=true,bool representation=false}) async {
 final client=HttpClient()..connectionTimeout=const Duration(seconds:15);
 try {
 final req=await client.openUrl(method,Uri.parse('$cloudUrl$path')).timeout(const Duration(seconds:20));
 req.headers.set('apikey',publicKey);
 if(auth && token!=null)req.headers.set('Authorization','Bearer $token');
 req.headers.contentType=ContentType.json;
 if(representation)req.headers.set('Prefer','return=representation');
 if(body!=null)req.write(jsonEncode(body));
 final res=await req.close().timeout(const Duration(seconds:20));
 final raw=await res.transform(utf8.decoder).join().timeout(const Duration(seconds:20));
 if(res.statusCode<200||res.statusCode>=300)throw Exception('Server response ${res.statusCode}');
 return raw.isEmpty?null:jsonDecode(raw);
 }finally{client.close(force:true);}
}
class Login extends StatefulWidget {const Login({super.key});@override State<Login> createState()=>_Login();}
class _Login extends State<Login>{
 final email=TextEditingController(),password=TextEditingController();bool busy=false;String error='';
 @override void dispose(){email.dispose();password.dispose();super.dispose();}
 Future<void> signIn()async{
 if(busy)return;setState((){busy=true;error='';});
 try{final result=await request('POST','/auth/v1/token?grant_type=password',auth:false,body:{'email':email.text.trim(),'password':password.text});
 final id=result['user']['id'] as String;
 if(!RegExp(r'^[a-fA-F0-9-]{36}$').hasMatch(id))throw Exception('Invalid account');
 setSession(result);owner=id;
 await openOwnerDb(id);
 password.clear();if(mounted)Navigator.of(context).pushReplacement(MaterialPageRoute(builder:(_)=>const Home()));
 }catch(e){token=null;refreshToken=null;expiresAt=null;owner=null;if(mounted)setState(()=>error='Login failed. Check credentials and internet.');}
 finally{if(mounted)setState(()=>busy=false);}
 }
 @override Widget build(BuildContext context)=>Scaffold(body:Center(child:SingleChildScrollView(padding:const EdgeInsets.all(24),child:ConstrainedBox(constraints:const BoxConstraints(maxWidth:420),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[const Icon(Icons.gavel,size:48),const SizedBox(height:16),Text('Adv.Sahil.OS',textAlign:TextAlign.center,style:Theme.of(context).textTheme.headlineMedium),const Text('Private workspace — cloud test',textAlign:TextAlign.center),const SizedBox(height:24),TextField(controller:email,keyboardType:TextInputType.emailAddress,decoration:const InputDecoration(labelText:'Email')),TextField(controller:password,obscureText:true,decoration:const InputDecoration(labelText:'Password')),const SizedBox(height:16),FilledButton(onPressed:busy?null:signIn,child:Text(busy?'Signing in…':'Sign in')),Text(error),const Text('Test data only. Internet required for login. Previous local records remain separate.')])))));
}
class App extends StatelessWidget {
 const App({super.key});
 @override Widget build(BuildContext context)=>MaterialApp(debugShowCheckedModeBanner:false,title:'Adv.Sahil.OS',theme:ThemeData(colorSchemeSeed:const Color(0xff416ba1),useMaterial3:true),darkTheme:ThemeData(colorSchemeSeed:const Color(0xff416ba1),brightness:Brightness.dark,useMaterial3:true),home:const Login());
}
class Home extends StatefulWidget {const Home({super.key}); @override State<Home> createState()=>_Home();}
class _Home extends State<Home> with WidgetsBindingObserver{
 Timer? poll; bool editing=false, foreground=true, leaving=false; String syncStatus="Waiting for sync";
 List<String> lastConflicts=[];
 void autoSync(){if(mounted && foreground && !editing && !syncing && !leaving) unawaited(cloudSync(automatic:true));}
 @override void didChangeAppLifecycleState(AppLifecycleState state){foreground=state==AppLifecycleState.resumed;if(foreground)autoSync();}
 @override void dispose(){poll?.cancel();WidgetsBinding.instance.removeObserver(this);super.dispose();}
 int tab=0; String query=''; String filter='All'; DateTime date=DateTime.now(); List<Map<String,Object?>> rows=[];
 @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);refresh();poll=Timer.periodic(const Duration(seconds:30),(_)=>autoSync());WidgetsBinding.instance.addPostFrameCallback((_)=>autoSync());}
 Future<void> refresh() async {final r=await db.query('matters',orderBy:'next_date IS NULL, next_date, title');if(mounted)setState(()=>rows=r);}
 Future<void> edit([Map<String,Object?>? row]) async {if(syncing||editing||leaving)return;editing=true;try{await Navigator.push(context,MaterialPageRoute(builder:(_)=>MatterForm(row:row)));await refresh();}finally{editing=false;autoSync();}}
 Future<void> detail(Map<String,Object?> row) async {if(syncing||editing||leaving)return;editing=true;try{await Navigator.push(context,MaterialPageRoute(builder:(_)=>Detail(id:row['id'] as String)));await refresh();}finally{editing=false;autoSync();}}
 bool syncing=false;
 static const fields=['id','court','number','title','client','stage','next_date','status','notes'];
 static const hearingFields=['id','matter_id','hearing_date','proceedings','next_date','stage'];
 Map<String,Object?> subset(Map r,List<String> keys)=>{for(final f in keys)f:r[f]};
 bool same(Map a,Map b,List<String> keys)=>keys.every((f)=>a[f]==b[f]);
 Future<List<Map<String,dynamic>>> fetchAll(String table) async {
 final result=<Map<String,dynamic>>[];
 for(int offset=0;;offset+=100){final page=await request('GET','/rest/v1/$table?select=*&order=id&limit=100&offset=$offset') as List;result.addAll(page.map((r)=>Map<String,dynamic>.from(r as Map)));if(page.length<100)break;}
 return result;
 }
 Future<void> remember(DatabaseExecutor t,Map r) async {await t.insert('sync_base',{'id':r['id'],'snapshot':jsonEncode(subset(r,fields))},conflictAlgorithm:ConflictAlgorithm.replace);}
 Future<void> cloudSync({bool automatic=false}) async {
 if(syncing||editing||leaving||!mounted)return;setState((){syncing=true;syncStatus="Synchronizing…";});
 String message='';bool failed=false;final conflicts=<String>[];int up=0,down=0,hcount=0;
 try{
 await renewSession();
 final local=await db.query('matters');final remote=await fetchAll('adv_matters');
 final byId={for(final r in remote)r['id']:r};final blocked=<Object?>{};
 final bases={for(final r in await db.query('sync_base'))r['id']:jsonDecode(r['snapshot'] as String) as Map};
 for(final r in local){final id=r['id'];final other=byId[id];final base=bases[id];
 if(other==null){if(base!=null){blocked.add(id);conflicts.add('${r['number']}: cloud record missing');continue;}await request('POST','/rest/v1/adv_matters',body:subset(r,fields));await remember(db,r);up++;}
 else if(same(r,other,fields)){await remember(db,r);}
 else if(base!=null&&same(other,base,fields)){
 final changed=await request('PATCH','/rest/v1/adv_matters?id=eq.$id&revision=eq.${other['revision']}',body:{for(final f in fields)if(f!='id')f:r[f]},representation:true) as List;
 if(changed.length!=1){blocked.add(id);conflicts.add('${r['number']}: changed during sync');continue;}await remember(db,r);up++;
 }else if(base!=null&&same(r,base,fields)){await db.transaction((t)async{await t.update('matters',subset(other,fields),where:'id=?',whereArgs:[id]);await remember(t,other);});down++;}
 else{blocked.add(id);conflicts.add('${r['number']}: local and cloud differ; neither overwritten');}
 }
 final localIds=local.map((r)=>r['id']).toSet();
 for(final r in remote){if(!localIds.contains(r['id'])){await db.transaction((t)async{await t.insert('matters',subset(r,fields));await remember(t,r);});down++;}}
 final lh=await db.query('hearings');final rh=await fetchAll('adv_hearings');final rhIds={for(final r in rh)r['id']:r};final lhIds=lh.map((r)=>r['id']).toSet();
 for(final h in lh){if(blocked.contains(h['matter_id']))continue;final other=rhIds[h['id']];if(other==null){await request('POST','/rest/v1/adv_hearings',body:subset(h,hearingFields));hcount++;}else if(!same(h,other,hearingFields)){conflicts.add('Hearing ${h['hearing_date']}: differing history retained');}}
 for(final h in rh){if(!blocked.contains(h['matter_id'])&&!lhIds.contains(h['id'])){await db.insert('hearings',subset(h,hearingFields));hcount++;}}
 message='Cases: $up uploaded, $down downloaded. Hearings transferred: $hcount. Conflicts: ${conflicts.length}.';
 }catch(e){failed=true;message='Sync interrupted: $e. Saved local records retained. Retry after checking connection or signing in again.';}
 try{await refresh();}catch(e){failed=true;message='Local refresh failed. Retry sync.';}if(mounted){setState((){syncing=false;lastConflicts=List.of(conflicts);syncStatus=failed?'Sync interrupted — retry pending':conflicts.isNotEmpty?'${conflicts.length} conflicts — review required':'Synced at ${TimeOfDay.now().format(context)}';});if(!automatic)await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Sync report'),content:SingleChildScrollView(child:Text([message,...conflicts].join('\n'))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close'))]));}
 }
 Future<void> logout()async{if(syncing||editing||leaving)return;leaving=true;poll?.cancel();token=null;refreshToken=null;expiresAt=null;owner=null;await db.close();if(mounted)Navigator.of(context).pushReplacement(MaterialPageRoute(builder:(_)=>const Login()));}
 @override Widget build(BuildContext context){final today=day(DateTime.now());final active=rows.where((r)=>r['status']=='Pending').toList();final filtered=rows.where((r)=>r.values.join(' ').toLowerCase().contains(query.toLowerCase()) && (filter=='All'||r['status']==filter)).toList();final board=active.where((r)=>r['next_date']==day(date)).toList();final items=tab==2?board:tab==1?filtered:active.where((r)=>r['next_date']==today).toList();
 return Scaffold(appBar:AppBar(title:const Text('Adv.Sahil.OS v0.3D'),actions:[IconButton(tooltip:'Sync cases and hearings',onPressed:syncing?null:()=>cloudSync(),icon:const Icon(Icons.cloud_sync)),IconButton(onPressed:syncing?null:refresh,icon:const Icon(Icons.refresh)),IconButton(tooltip:'Sign out',onPressed:syncing?null:logout,icon:const Icon(Icons.logout))]),floatingActionButton:FloatingActionButton.extended(onPressed:syncing?null:()=>edit(),icon:const Icon(Icons.add),label:const Text('New case')),bottomNavigationBar:MediaQuery.sizeOf(context).width>=800?null:NavigationBar(selectedIndex:tab,onDestinationSelected:(i)=>setState(()=>tab=i),destinations:const [NavigationDestination(icon:Icon(Icons.home_outlined),label:'Home'),NavigationDestination(icon:Icon(Icons.work_outline),label:'Cases'),NavigationDestination(icon:Icon(Icons.calendar_month),label:'Diary')]),body:Row(children:[if(MediaQuery.sizeOf(context).width>=800)NavigationRail(extended:MediaQuery.sizeOf(context).width>=1050,selectedIndex:tab,onDestinationSelected:(i)=>setState(()=>tab=i),destinations:const [NavigationRailDestination(icon:Icon(Icons.home_outlined),label:Text('Home')),NavigationRailDestination(icon:Icon(Icons.work_outline),label:Text('Cases')),NavigationRailDestination(icon:Icon(Icons.calendar_month),label:Text('Diary'))]),Expanded(child:ListView(padding:const EdgeInsets.all(20),children:[Card(child:ListTile(leading:Icon(syncing?Icons.sync: lastConflicts.isNotEmpty?Icons.warning_amber:Icons.cloud_outlined),title:Text(syncStatus),subtitle:const Text("Automatic sync while app is open · every 30 seconds"),onTap:syncing?null:()=>showDialog<void>(context:context,builder:(ctx)=>AlertDialog(title:const Text("Sync status"),content:SingleChildScrollView(child:Text([syncStatus,...lastConflicts].join("\n"))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text("Close"))])))),if(tab==0)...[Text('Your digital chamber',style:Theme.of(context).textTheme.headlineMedium),Wrap(spacing:12,runSpacing:12,children:[metric('Active cases',active.length),metric('Today',items.length),metric('Date awaited',active.where((r)=>r['next_date']==null).length)]),const SizedBox(height:16),const Text('Today’s court board'),const SizedBox(height:8),OutlinedButton.icon(onPressed:()=>setState((){tab=2;date=DateTime.now();}),icon:const Icon(Icons.calendar_month),label:const Text('Open today’s diary'))],if(tab==1)...[Text('My cases',style:Theme.of(context).textTheme.headlineSmall),const SizedBox(height:12),Wrap(spacing:8,children:[for(final f in ['All','Pending','Disposed','Archived']) ChoiceChip(label:Text(f),selected:filter==f,onSelected:(_)=>setState(()=>filter=f))]),const SizedBox(height:12),TextField(decoration:const InputDecoration(prefixIcon:Icon(Icons.search),labelText:'Search cases'),onChanged:(v)=>setState(()=>query=v))],if(tab==2)...[Text('Combined court diary',style:Theme.of(context).textTheme.headlineSmall),const SizedBox(height:8),Row(children:[IconButton(tooltip:'Previous day',onPressed:()=>setState(()=>date=DateTime(date.year,date.month,date.day-1)),icon:const Icon(Icons.chevron_left)),Expanded(child:OutlinedButton(onPressed:()=>setState(()=>date=DateTime.now()),child:const Text('Today'))),IconButton(tooltip:'Next day',onPressed:()=>setState(()=>date=DateTime(date.year,date.month,date.day+1)),icon:const Icon(Icons.chevron_right))]),ListTile(title:Text(day(date)),leading:const Icon(Icons.calendar_today),trailing:const Icon(Icons.edit_calendar),onTap:()async{final d=await showDatePicker(context:context,initialDate:date,firstDate:DateTime(1900),lastDate:DateTime(2200));if(d!=null&&mounted)setState(()=>date=d);}),Text('${board.length} matters listed')],if(items.isEmpty)const Padding(padding:EdgeInsets.all(24),child:Text('No cases to display.')),for(final r in items)Card(child:ListTile(title:Text('${r['number']} — ${r['title']}'),subtitle:Text('${r['court']} · ${r['stage']}\n${r['next_date']??'Date awaited'} · ${r['status']}'),isThreeLine:true,onTap:syncing?null:()=>detail(r),trailing:IconButton(icon:const Icon(Icons.edit_outlined),onPressed:syncing?null:()=>edit(r)))),const SizedBox(height:80)]))]));}
 Widget metric(String label,int n)=>Card(child:Padding(padding:const EdgeInsets.all(18),child:Column(children:[Text('$n',style:const TextStyle(fontSize:28)),Text(label)])));
}
class MatterForm extends StatefulWidget {final Map<String,Object?>? row;const MatterForm({super.key,this.row});@override State<MatterForm> createState()=>_MatterForm();}
class _MatterForm extends State<MatterForm>{final key=GlobalKey<FormState>();late Map<String,TextEditingController> c;String? next;String status='Pending';bool saving=false;
 @override void initState(){super.initState();c={for(final f in ['court','number','title','client','stage','notes']) f:TextEditingController(text:widget.row?[f]?.toString()??'')};next=widget.row?['next_date'] as String?;status=widget.row?['status'] as String? ?? 'Pending';}
 @override void dispose(){for(final x in c.values){x.dispose();}super.dispose();}
 Future<void> save() async {if(saving||!key.currentState!.validate())return;setState(()=>saving=true);try{final values=<String,Object?>{for(final e in c.entries)e.key:e.value.text.trim(),'next_date':next,'status':status};if(widget.row==null){await db.insert('matters',{'id':uuid.v4(),...values});}else{await db.update('matters',values,where:'id=?',whereArgs:[widget.row!['id']]);}if(mounted)Navigator.pop(context);}catch(e){if(mounted){setState(()=>saving=false);ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Save failed. Please retry.')));}}}
 @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:Text(widget.row==null?'New case':'Edit case')),body:Form(key:key,child:ListView(padding:const EdgeInsets.all(20),children:[for(final f in c.keys)Padding(padding:const EdgeInsets.only(bottom:12),child:TextFormField(controller:c[f],decoration:InputDecoration(labelText: {'court':'Court / authority (Civil, SDM, Tahsil, etc.)','number':'Case number / year','title':'Parties / case title','client':'Client','stage':'Current stage','notes':'Notes'}[f],border:const OutlineInputBorder()),maxLines:f=='notes'?4:1,validator:(v)=>['court','number','title','stage'].contains(f)&&(v??'').trim().isEmpty?'Required':null)),DropdownButtonFormField<String>(value:status,items:['Pending','Disposed','Archived'].map((s)=>DropdownMenuItem(value:s,child:Text(s))).toList(),onChanged:(v)=>setState(()=>status=v!)),ListTile(title:Text(next??'Next date awaited'),onTap:()async{final d=await showDatePicker(context:context,initialDate:DateTime.tryParse(next??'')??DateTime.now(),firstDate:DateTime(1900),lastDate:DateTime(2200));if(d!=null&&mounted)setState(()=>next=day(d));},trailing:IconButton(onPressed:()=>setState(()=>next=null),icon:const Icon(Icons.clear))),FilledButton(onPressed:saving?null:save,child:const Text('Save case'))])));
}
class Detail extends StatefulWidget{final String id;const Detail({super.key,required this.id});@override State<Detail> createState()=>_Detail();}
class _Detail extends State<Detail>{Map<String,Object?>? matter;List<Map<String,Object?>> history=[];@override void initState(){super.initState();load();}Future<void> load()async{final r=await db.query('matters',where:'id=?',whereArgs:[widget.id]);final h=await db.query('hearings',where:'matter_id=?',whereArgs:[widget.id],orderBy:'hearing_date DESC');if(mounted)setState(()=>{matter=r.first,history=h});}
 Future<void> hearing()async{await Navigator.push(context,MaterialPageRoute(builder:(_)=>HearingForm(id:widget.id,stage:matter!['stage'] as String)));await load();}
 @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Case workspace')),body:matter==null?const Center(child:CircularProgressIndicator()):ListView(padding:const EdgeInsets.all(16),children:[Text('${matter!['number']} — ${matter!['title']}',style:Theme.of(context).textTheme.headlineSmall),for(final f in ['court','client','stage','status','next_date','notes'])ListTile(title:Text(f),subtitle:Text('${matter![f]??'Awaited'}')),FilledButton(onPressed:hearing,child:const Text('Record hearing')),const SizedBox(height:16),const Text('Personal Roznama'),for(final h in history)Card(child:ListTile(title:Text('${h['hearing_date']} · ${h['stage']}'),subtitle:Text('${h['proceedings']}\nNext: ${h['next_date']??'Awaited'}')))]));}
class HearingForm extends StatefulWidget{final String id,stage;const HearingForm({super.key,required this.id,required this.stage});@override State<HearingForm> createState()=>_HearingForm();}
class _HearingForm extends State<HearingForm>{DateTime heard=DateTime.now();DateTime? next;final notes=TextEditingController();late final TextEditingController stage;bool saving=false;@override void initState(){super.initState();stage=TextEditingController(text:widget.stage);}@override void dispose(){notes.dispose();stage.dispose();super.dispose();}
 Future<void> pick(bool future)async{final d=await showDatePicker(context:context,initialDate:future?(next??heard):heard,firstDate:DateTime(1900),lastDate:DateTime(2200));if(d!=null&&mounted)setState(()=>future?next=d:heard=d);}
 Future<void> save()async{if(saving||stage.text.trim().isEmpty)return;if(next!=null&&day(next!).compareTo(day(heard))<0){ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Next date cannot precede hearing.')));return;}setState(()=>saving=true);try{await db.transaction((t)async{await t.insert('hearings',{'id':uuid.v4(),'matter_id':widget.id,'hearing_date':day(heard),'proceedings':notes.text,'next_date':next==null?null:day(next!),'stage':stage.text});await t.update('matters',{'next_date':next==null?null:day(next!),'stage':stage.text},where:'id=?',whereArgs:[widget.id]);});if(mounted)Navigator.pop(context);}catch(e){if(mounted){setState(()=>saving=false);ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Hearing save failed.')));}}}
 @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Record hearing')),body:ListView(padding:const EdgeInsets.all(20),children:[ListTile(title:Text('Hearing: ${day(heard)}'),onTap:()=>pick(false)),TextField(controller:notes,maxLines:5,decoration:const InputDecoration(labelText:'Proceedings')),TextField(controller:stage,decoration:const InputDecoration(labelText:'Next stage')),ListTile(title:Text(next==null?'Next date awaited':day(next!)),onTap:()=>pick(true),trailing:IconButton(onPressed:()=>setState(()=>next=null),icon:const Icon(Icons.clear))),FilledButton(onPressed:saving?null:save,child:const Text('Save hearing'))]));}
