import 'dart:io';
import 'package:local_auth/local_auth.dart';
import 'dart:async';
import 'dart:convert';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:flutter/material.dart';
import 'package:sqflite/sqflite.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:path/path.dart' as p;
import 'package:uuid/uuid.dart';

late Database db;
late SharedPreferences prefs;
final privacyLocked=ValueNotifier<bool>(false);
final privacyEnabled=ValueNotifier<bool>(true);
final sessionChanged=ValueNotifier<int>(0);

const uuid = Uuid();
String day(DateTime d) => d.toIso8601String().substring(0,10);
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  if (Platform.isWindows) { sqfliteFfiInit(); databaseFactory = databaseFactoryFfi; }
  prefs=await SharedPreferences.getInstance();
  appearance.value=ThemeMode.values.firstWhere((m)=>m.name==prefs.getString('appearance'),orElse:()=>ThemeMode.system);
  privacyEnabled.value=prefs.getBool('privacy_enabled')??true;
  runApp(const App());
}
Future<void> openOwnerDb(String owner) async {
  db = await openDatabase(p.join(await getDatabasesPath(),'adv_sahil_$owner.db'),version:3,onUpgrade:(d,old,v) async {if(old<2)await d.execute('CREATE TABLE sync_base(id TEXT PRIMARY KEY, snapshot TEXT NOT NULL)');if(old<3){await d.execute('CREATE TABLE client_profiles(id TEXT PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL, address TEXT NOT NULL, notes TEXT NOT NULL)');await d.execute('CREATE TABLE client_case_links(matter_id TEXT PRIMARY KEY REFERENCES matters(id), client_id TEXT NOT NULL REFERENCES client_profiles(id))');}},onConfigure:(d)=>d.execute('PRAGMA foreign_keys=ON'),onCreate:(d,v) async {
    await d.execute('CREATE TABLE matters(id TEXT PRIMARY KEY, court TEXT NOT NULL, number TEXT NOT NULL, title TEXT NOT NULL, client TEXT NOT NULL, stage TEXT NOT NULL, next_date TEXT, status TEXT NOT NULL, notes TEXT NOT NULL)');
    await d.execute('CREATE TABLE hearings(id TEXT PRIMARY KEY, matter_id TEXT NOT NULL REFERENCES matters(id), hearing_date TEXT NOT NULL, proceedings TEXT NOT NULL, next_date TEXT, stage TEXT NOT NULL)');
    await d.execute('CREATE INDEX matter_date ON matters(next_date)');
    await d.execute('CREATE TABLE client_profiles(id TEXT PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL, address TEXT NOT NULL, notes TEXT NOT NULL)');
    await d.execute('CREATE TABLE client_case_links(matter_id TEXT PRIMARY KEY REFERENCES matters(id), client_id TEXT NOT NULL REFERENCES client_profiles(id))');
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
 setSession(result);owner=id;await prefs.setString('account_email_$id',email.text.trim());
 await openOwnerDb(id);
 sessionChanged.value++;
 password.clear();if(mounted)Navigator.of(context).pushReplacement(MaterialPageRoute(builder:(_)=>const Home()));
 }catch(e){token=null;refreshToken=null;expiresAt=null;owner=null;if(mounted)setState(()=>error='Login failed. Check credentials and internet.');}
 finally{if(mounted)setState(()=>busy=false);}
 }
 @override Widget build(BuildContext context)=>Scaffold(body:Center(child:SingleChildScrollView(padding:const EdgeInsets.all(24),child:ConstrainedBox(constraints:const BoxConstraints(maxWidth:420),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[const Icon(Icons.gavel,size:48),const SizedBox(height:16),Text('Adv.Sahil.OS',textAlign:TextAlign.center,style:Theme.of(context).textTheme.headlineMedium),const Text('Private legal workspace',textAlign:TextAlign.center),const SizedBox(height:24),TextField(controller:email,keyboardType:TextInputType.emailAddress,decoration:const InputDecoration(labelText:'Email')),TextField(controller:password,obscureText:true,decoration:const InputDecoration(labelText:'Password')),const SizedBox(height:16),FilledButton(onPressed:busy?null:signIn,child:Text(busy?'Signing in…':'Sign in')),Text(error),const Text('Test data only. Internet required for login. Previous local records remain separate.')])))));
}
final appearance=ValueNotifier<ThemeMode>(ThemeMode.system);
class App extends StatelessWidget {
 const App({super.key});
 ThemeData design(Brightness brightness){final dark=brightness==Brightness.dark;final scheme=ColorScheme.fromSeed(seedColor:const Color(0xff4269a5),brightness:brightness);return ThemeData(useMaterial3:true,colorScheme:scheme,scaffoldBackgroundColor:dark?const Color(0xff101827):const Color(0xffedf3fa),cardTheme:CardThemeData(elevation:0,color:dark?const Color(0xff202d40):Colors.white,shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(22),side:BorderSide(color:scheme.outlineVariant))),inputDecorationTheme:InputDecorationTheme(filled:true,border:OutlineInputBorder(borderRadius:BorderRadius.circular(16))),navigationRailTheme:NavigationRailThemeData(backgroundColor:dark?const Color(0xff172235):const Color(0xfff7faff)),appBarTheme:const AppBarTheme(centerTitle:false));}
 @override Widget build(BuildContext context)=>ValueListenableBuilder<ThemeMode>(valueListenable:appearance,builder:(context,mode,_)=>MaterialApp(debugShowCheckedModeBanner:false,title:'Adv.Sahil.OS',theme:design(Brightness.light),darkTheme:design(Brightness.dark),themeMode:mode,builder:(context,child)=>PrivacyGate(child:child!),home:const Login()));
}
class Home extends StatefulWidget {const Home({super.key}); @override State<Home> createState()=>_Home();}
class _Home extends State<Home> with WidgetsBindingObserver{
 Timer? poll; bool editing=false, foreground=true, leaving=false; String syncStatus="Waiting for sync";
 List<String> lastConflicts=[];
 void autoSync(){if(mounted && !privacyLocked.value && foreground && !editing && !syncing && !leaving) unawaited(cloudSync(automatic:true));}
 @override void didChangeAppLifecycleState(AppLifecycleState state){foreground=state==AppLifecycleState.resumed;if(foreground)autoSync();}
 @override void dispose(){poll?.cancel();WidgetsBinding.instance.removeObserver(this);super.dispose();}
 int tab=0; int diaryDays=1; String courtFilter='All';
 Future<void> settings() async {if(syncing||editing||leaving)return;editing=true;try{await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Workspace settings'),content:ValueListenableBuilder<ThemeMode>(valueListenable:appearance,builder:(context,mode,_)=>Column(mainAxisSize:MainAxisSize.min,children:[const Text('Appearance'),for(final m in ThemeMode.values)RadioListTile<ThemeMode>(value:m,groupValue:mode,onChanged:(v){if(v!=null){appearance.value=v;prefs.setString('appearance',v.name);}},title:Text(m.name)),ValueListenableBuilder<bool>(valueListenable:privacyEnabled,builder:(context,value,_)=>SwitchListTile(title:const Text('Lock on leaving app'),value:value,onChanged:(v){privacyEnabled.value=v;prefs.setBool('privacy_enabled',v);})),const Text('Workspace locks after five minutes without keyboard or pointer activity. Password unlock requires internet. Device unlock is optional. Local records are not encrypted.')])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Done'))]));}finally{editing=false;autoSync();}}
 Future<void> branding() async {
 if(owner==null||editing||syncing)return;
 final k='branding_$owner';final c=TextEditingController(text:prefs.getString(k)??'Adv.Sahil.OS');
 editing=true;
 try{final value=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Workspace branding'),content:TextField(controller:c,maxLength:60,decoration:const InputDecoration(labelText:'Chamber display name')),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,c.text.trim()),child:const Text('Save'))]));if(value!=null&&value.isNotEmpty){await prefs.setString(k,value);if(mounted)setState((){});}}finally{c.dispose();editing=false;autoSync();}
 }
 Future<void> clients() async {if(syncing||editing||leaving)return;editing=true;try{await Navigator.push(context,MaterialPageRoute(builder:(_)=>ClientDirectory(rows:rows)));}finally{editing=false;autoSync();}}
 String query=''; String filter='All'; DateTime date=DateTime.now(); List<Map<String,Object?>> rows=[];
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
 Future<int> syncClients(List<String> conflicts) async {
 const keys=['id','name','phone','address','notes'];
 final local=await db.query('client_profiles');
 final remote=await fetchAll('adv_clients');
 final byId={for(final r in remote)r['id']:r};
 final localIds=local.map((r)=>r['id']).toSet();
 int count=0;
 Future<void> rememberClient(Map r) async {await db.insert('sync_base',{'id':'client:${r['id']}','snapshot':jsonEncode(subset(r,keys))},conflictAlgorithm:ConflictAlgorithm.replace);}
 for(final r in local){final id=r['id'];final other=byId[id];final saved=await db.query('sync_base',where:'id=?',whereArgs:['client:$id']);final base=saved.isEmpty?null:jsonDecode(saved.first['snapshot'] as String) as Map;
 if(other==null){if(base!=null){conflicts.add('Client $id: cloud record missing');continue;}await request('POST','/rest/v1/adv_clients',body:subset(r,keys));await rememberClient(r);count++;}
 else if(same(r,other,keys)){await rememberClient(r);}
 else if(base!=null&&same(other,base,keys)){final changed=await request('PATCH','/rest/v1/adv_clients?id=eq.$id&revision=eq.${other['revision']}',body:{for(final k in keys)if(k!='id')k:r[k]},representation:true) as List;if(changed.length==1){await rememberClient(r);count++;}else{conflicts.add('Client $id: concurrent edit');}}
 else if(base!=null&&same(r,base,keys)){await db.update('client_profiles',subset(other,keys),where:'id=?',whereArgs:[id]);await rememberClient(other);count++;}
 else{conflicts.add('Client $id: differing versions retained');}}
 for(final r in remote){if(!localIds.contains(r['id'])){await db.insert('client_profiles',subset(r,keys));await rememberClient(r);count++;}}
 final links=await db.query('client_case_links');final cloudLinks=await fetchAll('adv_client_links');final cloudById={for(final r in cloudLinks)r['id']:r};final localById={for(final r in links)r['matter_id']:r};
 for(final r in links){final id=r['matter_id'];final other=cloudById[id];if(other==null){await request('POST','/rest/v1/adv_client_links',body:{'id':id,'client_id':r['client_id']});count++;}else if(other['client_id']!=r['client_id']){conflicts.add('Case $id: different client links retained');}}
 for(final r in cloudLinks){if(!localById.containsKey(r['id'])){await db.insert('client_case_links',{'matter_id':r['id'],'client_id':r['client_id']});count++;}}
 return count;
 }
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
 final clientCount=await syncClients(conflicts);
 message='Client transfers: $clientCount. Cases: $up uploaded, $down downloaded. Hearings transferred: $hcount. Conflicts: ${conflicts.length}.';
 }catch(e){failed=true;message='Sync interrupted: $e. Saved local records retained. Retry after checking connection or signing in again.';}
 try{await refresh();}catch(e){failed=true;message='Local refresh failed. Retry sync.';}if(mounted){setState((){syncing=false;lastConflicts=List.of(conflicts);syncStatus=failed?'Sync interrupted — retry pending':conflicts.isNotEmpty?'${conflicts.length} conflicts — review required':'Synced at ${TimeOfDay.now().format(context)}';});if(!automatic)await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Sync report'),content:SingleChildScrollView(child:Text([message,...conflicts].join('\n'))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close'))]));}
 }
 Future<void> logout()async{if(syncing||editing||leaving)return;leaving=true;poll?.cancel();token=null;refreshToken=null;expiresAt=null;owner=null;sessionChanged.value++;await db.close();if(mounted)Navigator.of(context).pushReplacement(MaterialPageRoute(builder:(_)=>const Login()));}
 @override Widget build(BuildContext context){final today=day(DateTime.now());final active=rows.where((r)=>r['status']=='Pending').toList();final filtered=rows.where((r)=>r.values.join(' ').toLowerCase().contains(query.toLowerCase()) && (filter=='All'||r['status']==filter) && (courtFilter=='All'||r['court']==courtFilter)).toList();final end=day(DateTime(date.year,date.month,date.day+diaryDays));final board=active.where((r){final d=r['next_date'] as String?;return d!=null&&d.compareTo(day(date))>=0&&d.compareTo(end)<0;}).toList();final items=tab==2?board:tab==1?filtered:active.where((r)=>r['next_date']==today).toList();
 return Scaffold(appBar:AppBar(title:const Text('Adv.Sahil.OS v0.6 test 4'),actions:[IconButton(tooltip:'Lock workspace',onPressed:(){FocusManager.instance.primaryFocus?.unfocus();privacyLocked.value=true;},icon:const Icon(Icons.lock_outline)),IconButton(tooltip:'Settings',onPressed:settings,icon:const Icon(Icons.settings_outlined)),IconButton(tooltip:'Sync cases, hearings and clients',onPressed:syncing?null:()=>cloudSync(),icon:const Icon(Icons.cloud_sync)),IconButton(tooltip: 'Refresh local records',onPressed:syncing?null:refresh,icon:const Icon(Icons.refresh)),IconButton(tooltip:'Sign out',onPressed:syncing?null:logout,icon:const Icon(Icons.logout))]),floatingActionButton:FloatingActionButton.extended(onPressed:syncing?null:()=>edit(),icon:const Icon(Icons.add),label:const Text('New case')),bottomNavigationBar:MediaQuery.sizeOf(context).width>=800?null:NavigationBar(selectedIndex:tab,onDestinationSelected:(i)=>setState(()=>tab=i),destinations:const [NavigationDestination(icon:Icon(Icons.home_outlined),label:'Home'),NavigationDestination(icon:Icon(Icons.work_outline),label:'Cases'),NavigationDestination(icon:Icon(Icons.calendar_month),label:'Diary')]),body:Row(children:[if(MediaQuery.sizeOf(context).width>=800)NavigationRail(extended:MediaQuery.sizeOf(context).width>=1050,selectedIndex:tab,onDestinationSelected:(i)=>setState(()=>tab=i),destinations:const [NavigationRailDestination(icon:Icon(Icons.home_outlined),label:Text('Home')),NavigationRailDestination(icon:Icon(Icons.work_outline),label:Text('Cases')),NavigationRailDestination(icon:Icon(Icons.calendar_month),label:Text('Diary'))]),Expanded(child:ListView(padding:const EdgeInsets.all(20),children:[Card(child:ListTile(leading:Icon(syncing?Icons.sync: lastConflicts.isNotEmpty?Icons.warning_amber:Icons.cloud_outlined),title:Text(syncStatus),subtitle:const Text("Automatic sync while app is open · every 30 seconds"),onTap:syncing?null:()=>showDialog<void>(context:context,builder:(ctx)=>AlertDialog(title:const Text("Sync status"),content:SingleChildScrollView(child:Text([syncStatus,...lastConflicts].join("\n"))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text("Close"))])))),if(tab==0)...[Text(prefs.getString('branding_$owner')??'Your digital chamber',style:Theme.of(context).textTheme.headlineMedium),Wrap(spacing:12,runSpacing:12,children:[metric('Active cases',active.length),metric('Today',items.length),metric('Date awaited',active.where((r)=>r['next_date']==null).length)]),const SizedBox(height:16),if(lastConflicts.isNotEmpty)Card(child:ListTile(leading:const Icon(Icons.warning_amber),title:Text('${lastConflicts.length} sync conflicts'),subtitle:const Text('Review details; no automatic overwrite'),onTap:()=>showDialog<void>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Conflict review'),content:SingleChildScrollView(child:Text(lastConflicts.join('\n'))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close'))])))),OutlinedButton.icon(onPressed:syncing?null:hearingAlerts,icon:const Icon(Icons.notifications_outlined),label:const Text('Hearing alerts and overdue dates')),OutlinedButton.icon(onPressed:branding,icon:const Icon(Icons.badge_outlined),label:const Text('Chamber branding')),OutlinedButton.icon(onPressed:clients,icon:const Icon(Icons.people_outline),label:const Text('Client directory')),const SizedBox(height:12),const Text('Today’s court board'),const SizedBox(height:8),OutlinedButton.icon(onPressed:()=>setState((){tab=2;date=DateTime.now();}),icon:const Icon(Icons.calendar_month),label:const Text('Open today’s diary'))],if(tab==1)...[Text('My cases',style:Theme.of(context).textTheme.headlineSmall),const SizedBox(height:12),Wrap(spacing:8,children:[for(final f in ['All','Pending','Disposed','Archived']) ChoiceChip(label:Text(f),selected:filter==f,onSelected:(_)=>setState(()=>filter=f))]),const SizedBox(height:12),TextField(decoration:const InputDecoration(prefixIcon:Icon(Icons.search),labelText:'Search cases'),onChanged:(v)=>setState(()=>query=v)),const SizedBox(height:12),DropdownButtonFormField<String>(value:({ 'All',...rows.map((r)=>r['court'].toString())}).contains(courtFilter)?courtFilter:'All',decoration:const InputDecoration(labelText:'Court / authority'),items:[for(final c in {'All',...rows.map((r)=>r['court'].toString())})DropdownMenuItem(value:c,child:Text(c,overflow:TextOverflow.ellipsis))],isExpanded:true,onChanged:(v)=>setState(()=>courtFilter=v??'All'))],if(tab==2)...[Text('Combined court diary',style:Theme.of(context).textTheme.headlineSmall),Wrap(spacing:8,children:[for(final n in [1,7,30])ChoiceChip(label:Text(n==1?'Day':n==7?'7 days':'30 days'),selected:diaryDays==n,onSelected:(_)=>setState(()=>diaryDays=n))]),const SizedBox(height:8),Row(children:[IconButton(tooltip:'Previous day',onPressed:()=>setState(()=>date=DateTime(date.year,date.month,date.day-diaryDays)),icon:const Icon(Icons.chevron_left)),Expanded(child:OutlinedButton(onPressed:()=>setState(()=>date=DateTime.now()),child:const Text('Today'))),IconButton(tooltip:'Next day',onPressed:()=>setState(()=>date=DateTime(date.year,date.month,date.day+diaryDays)),icon:const Icon(Icons.chevron_right))]),ListTile(title:Text(diaryDays==1?MaterialLocalizations.of(context).formatFullDate(date):'${MaterialLocalizations.of(context).formatFullDate(date)} — ${MaterialLocalizations.of(context).formatFullDate(DateTime(date.year,date.month,date.day+diaryDays-1))}'),leading:const Icon(Icons.calendar_today),trailing:const Icon(Icons.edit_calendar),onTap:()async{final d=await showDatePicker(context:context,initialDate:date,firstDate:DateTime(1900),lastDate:DateTime(2200));if(d!=null&&mounted)setState(()=>date=d);}),Card(child:Padding(padding:const EdgeInsets.all(12),child:CalendarDatePicker(key:ValueKey(day(date)),initialDate:date,firstDate:DateTime(1900),lastDate:DateTime(2200),onDateChanged:(d)=>setState(()=>date=d)))),Text('${board.length} matters listed')],if(items.isEmpty)Card(child:Padding(padding:const EdgeInsets.all(24),child:Column(children:[const Icon(Icons.event_available,size:40),const SizedBox(height:12),Text(tab==2?'No hearings recorded for this period.':'No cases to display.'),if(tab==2)const Text('Select another date or check Date awaited in Hearing alerts.')])) ),for(final r in items)Card(child:ListTile(title:Text('${r['number']} — ${r['title']}'),subtitle:Text('${r['court']} · ${r['stage']}\n${r['next_date']??'Date awaited'} · ${r['status']}'),isThreeLine:true,onTap:syncing?null:()=>detail(r),trailing:IconButton(icon:const Icon(Icons.edit_outlined),onPressed:syncing?null:()=>edit(r)))),const SizedBox(height:80)]))]));}
 Future<void> hearingAlerts() async {
 if(editing||syncing||leaving)return;
 editing=true;
 try {
 final now=DateTime.now(); final today=day(now); final limit=day(DateTime(now.year,now.month,now.day+7));
 final pending=rows.where((r)=>r['status']=='Pending').toList();
 final dated=pending.where((r)=>r['next_date']!=null).toList()..sort((a,b)=>a['next_date'].toString().compareTo(b['next_date'].toString()));
 final overdue=dated.where((r)=>r['next_date'].toString().compareTo(today)<0).toList();
 final upcoming=dated.where((r)=>r['next_date'].toString().compareTo(today)>=0&&r['next_date'].toString().compareTo(limit)<0).toList();
 final awaited=pending.where((r)=>r['next_date']==null).toList();
 await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Hearing alerts'),content:SizedBox(width:480,child:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[const Text('Based on saved diary dates. Verify dates with the court. No background notifications.'),for(final group in <String,List<Map<String,Object?>>>{'Past dates — review required':overdue,'Today and next 6 days':upcoming,'Date awaited':awaited}.entries)...[const SizedBox(height:16),Text('${group.key} (${group.value.length})',style:Theme.of(ctx).textTheme.titleMedium),if(group.value.isEmpty)const Text('None'),for(final r in group.value)ListTile(contentPadding:EdgeInsets.zero,title:Text('${r['number']} — ${r['title']}'),subtitle:Text("${r['court']} · ${r['next_date']??'Awaited'}"))]]))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close'))]));
 }finally{editing=false;autoSync();}
 }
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

class ClientDirectory extends StatefulWidget {final List<Map<String,Object?>> rows;const ClientDirectory({super.key,required this.rows});@override State<ClientDirectory> createState()=>_ClientDirectory();}
class _ClientDirectory extends State<ClientDirectory>{
 String query=''; List<Map<String,Object?>> profiles=[]; List<Map<String,Object?>> links=[]; bool loading=true;
 @override void initState(){super.initState();load();}
 Future<void> load() async {final p=await db.query('client_profiles',orderBy:'name');final l=await db.query('client_case_links');if(mounted)setState((){profiles=p;links=l;loading=false;});}
 Future<void> edit([Map<String,Object?>? row]) async {
 final fields=['name','phone','address','notes'];final c={for(final f in fields) f:TextEditingController(text:row?[f]?.toString()??'')};
 final result=await showDialog<Map<String,Object?>>(context:context,builder:(ctx)=>AlertDialog(title:Text(row==null?'New client':'Edit client'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[for(final f in fields)TextField(controller:c[f],decoration:InputDecoration(labelText:f))])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:(){if(c['name']!.text.trim().isEmpty)return;Navigator.pop(ctx,{for(final f in fields)f:c[f]!.text.trim()});},child:const Text('Save'))]));
 for(final x in c.values){x.dispose();}if(result==null)return;
 if(row==null){await db.insert('client_profiles',{'id':uuid.v4(),...result});}else{await db.update('client_profiles',result,where:'id=?',whereArgs:[row['id']]);}await load();
 }
 Future<void> linkCase(Map<String,Object?> profile) async {final id=await showDialog<String>(context:context,builder:(ctx)=>SimpleDialog(title:const Text('Select unlinked case'),children:[for(final r in widget.rows.where((r)=>!links.any((l)=>l['matter_id']==r['id'])))SimpleDialogOption(onPressed:()=>Navigator.pop(ctx,r['id'] as String),child:Text('${r['number']} — ${r['title']}'))]));if(id==null)return;await db.insert('client_case_links',{'matter_id':id,'client_id':profile['id']});await load();}
 @override Widget build(BuildContext context){final q=query.toLowerCase();return Scaffold(appBar:AppBar(title:const Text('Client directory')),floatingActionButton:FloatingActionButton(onPressed:()=>edit(),child:const Icon(Icons.person_add)),body:loading?const Center(child:CircularProgressIndicator()):ListView(padding:const EdgeInsets.all(20),children:[const Text('Client profiles and links synchronize with your account. Existing case names are retained.'),TextField(decoration:const InputDecoration(labelText:'Search clients or cases'),onChanged:(v)=>setState(()=>query=v)),for(final p in profiles.where((p)=>['name','phone'].any((f)=>p[f].toString().toLowerCase().contains(q))))Card(child:ExpansionTile(title:Text(p['name'].toString()),subtitle:Text(p['phone'].toString()),children:[ListTile(title:Text(p['address'].toString()),subtitle:Text(p['notes'].toString())),TextButton(onPressed:()=>edit(p),child:const Text('Edit profile')),TextButton(onPressed:()=>linkCase(p),child:const Text('Link case')),for(final r in widget.rows.where((r)=>links.any((l)=>l['client_id']==p['id']&&l['matter_id']==r['id'])))ListTile(title:Text('${r['number']} — ${r['title']}'),onTap:()=>Navigator.push(context,MaterialPageRoute(builder:(_)=>Detail(id:r['id'] as String))))])),const Padding(padding:EdgeInsets.all(12),child:Text('Unlinked existing cases')),for(final r in widget.rows.where((r)=>!links.any((l)=>l['matter_id']==r['id'])&&('${r['client']} ${r['number']} ${r['title']}').toLowerCase().contains(q)))ListTile(title:Text('${r['client']} — ${r['number']}'),subtitle:Text(r['title'].toString()),onTap:()=>Navigator.push(context,MaterialPageRoute(builder:(_)=>Detail(id:r['id'] as String))))]));}
}

// Screen privacy only: does not encrypt the database or protect against OS access.
class PrivacyGate extends StatefulWidget {
 final Widget child;
 const PrivacyGate({super.key,required this.child});
 @override State<PrivacyGate> createState()=>_PrivacyGate();
}
class _PrivacyGate extends State<PrivacyGate> with WidgetsBindingObserver {
 final password=TextEditingController(); final deviceAuth=LocalAuthentication(); bool busy=false, enableDeviceUnlock=false; String error=''; String? lastOwner; Timer? idleTimer;
 void resetIdle(){idleTimer?.cancel();if(owner!=null&&!privacyLocked.value)idleTimer=Timer(const Duration(minutes:5),(){if(mounted&&owner!=null&&!busy){FocusManager.instance.primaryFocus?.unfocus();privacyLocked.value=true;}});}
 void lockChanged(){if(privacyLocked.value){idleTimer?.cancel();}else{resetIdle();}}
 Future<void> unlockDevice() async {
 final expected=owner; if(busy||expected==null||prefs.getBool('device_unlock_$expected')!=true)return;
 setState((){busy=true;error='';});
 try {final ok=await deviceAuth.authenticate(localizedReason:'Unlock your legal workspace',options:const AuthenticationOptions(biometricOnly:false)); if(ok&&mounted&&owner==expected){password.clear();enableDeviceUnlock=false;privacyLocked.value=false;} }catch(_){if(mounted)setState(()=>error='Device authentication unavailable. Use account password.');}finally{if(mounted)setState(()=>busy=false);}
 }
 Future<void> configureDeviceUnlock(String expected) async {
 if(!enableDeviceUnlock){await prefs.remove('device_unlock_$expected');return;}
 try {final ok=await deviceAuth.authenticate(localizedReason:'Enable device authentication for this workspace',options:const AuthenticationOptions(biometricOnly:false)); if(ok&&owner==expected)await prefs.setBool('device_unlock_$expected',true);}catch(_){await prefs.remove('device_unlock_$expected');}
 }
 @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);privacyLocked.addListener(lockChanged);sessionChanged.addListener(resetIdle);resetIdle();}
 @override void dispose(){idleTimer?.cancel();privacyLocked.removeListener(lockChanged);sessionChanged.removeListener(resetIdle);WidgetsBinding.instance.removeObserver(this);password.dispose();super.dispose();}
 @override void didChangeAppLifecycleState(AppLifecycleState state){
 if(!busy&&owner!=null&&privacyEnabled.value&&(state==AppLifecycleState.paused||state==AppLifecycleState.hidden)){FocusManager.instance.primaryFocus?.unfocus();password.clear();privacyLocked.value=true;}
 }
 Future<void> unlock() async {
 if(busy||owner==null)return;
 final expected=owner;setState((){busy=true;error='';});
 try{
 final result=await request('POST','/auth/v1/token?grant_type=password',auth:false,body:{'email':prefs.getString('account_email_$expected'),'password':password.text});
 if(result['user']['id']!=expected||owner!=expected)throw Exception('Account mismatch');
 // Do not replace the active sync session: it may have an in-flight request.
 if(enableDeviceUnlock)await configureDeviceUnlock(expected!);
 if(owner!=expected)return;
 if(mounted){password.clear();enableDeviceUnlock=false;privacyLocked.value=false;}
 }catch(_){if(mounted)setState(()=>error='Unable to unlock. Check password and internet.');}
 finally{if(mounted){password.clear();setState(()=>busy=false);}}
 }
 @override Widget build(BuildContext context)=>ValueListenableBuilder<bool>(valueListenable:privacyLocked,builder:(context,locked,_)=>Stack(fit:StackFit.expand,children:[
 ExcludeSemantics(excluding:locked,child:IgnorePointer(ignoring:locked,child:Offstage(offstage:locked,child:Listener(behavior:HitTestBehavior.translucent,onPointerDown:(_)=>resetIdle(),onPointerSignal:(_)=>resetIdle(),child:Focus(onKeyEvent:(node,event){resetIdle();return KeyEventResult.ignored;},child:widget.child))))),
 if(locked) Material(color:Theme.of(context).scaffoldBackgroundColor,child:Center(child:SingleChildScrollView(padding:const EdgeInsets.all(24),child:ConstrainedBox(constraints:const BoxConstraints(maxWidth:420),child:Column(mainAxisSize:MainAxisSize.min,children:[const Icon(Icons.lock_outline,size:48),const SizedBox(height:16),const Text('Workspace locked'),const SizedBox(height:16),TextField(controller:password,obscureText:true,decoration:const InputDecoration(labelText:'Account password'),onSubmitted:(_)=>unlock()),const SizedBox(height:12),CheckboxListTile(value:enableDeviceUnlock||prefs.getBool('device_unlock_$owner')==true,onChanged:busy?null:(v){setState(()=>enableDeviceUnlock=v??false);if(v==false)prefs.remove('device_unlock_$owner');},title:const Text('Enable device unlock after password verification')),if(prefs.getBool('device_unlock_$owner')==true) OutlinedButton(onPressed:busy?null:unlockDevice,child:const Text('Unlock with device authentication')),FilledButton(onPressed:busy?null:unlock,child:Text(busy?'Verifying...':'Unlock')),Text(error)])))))
 ]));
}
