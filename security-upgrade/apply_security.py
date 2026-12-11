"""Phase 11: owner-scoped sync controls and read-only workspace health checks."""
from pathlib import Path
import argparse

DART=r"""import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:sqflite/sqflite.dart';
import 'package:cryptography/cryptography.dart';
import 'document_store.dart';

String autoSyncKey(String owner)=>'workspace_auto_sync_'+owner;
bool autoSyncAllowed(SharedPreferences prefs,String? owner)=>
  owner!=null&&(prefs.getBool(autoSyncKey(owner))??true);

class WorkspaceHealth {
  const WorkspaceHealth({required this.sqliteOk,required this.foreignKeyIssues,
    required this.conflicts,required this.documents,required this.missing,
    required this.changed});
  final bool sqliteOk;
  final int foreignKeyIssues,conflicts,documents,missing,changed;
}

Future<WorkspaceHealth> inspectWorkspace(Database database,String owner,
    {required bool Function() active,required void Function(int,int) progress})async{
  final quick=await database.rawQuery('PRAGMA quick_check');
  final sqliteOk=quick.length==1&&quick.first.values.single=='ok';
  final foreign=await database.rawQuery('PRAGMA foreign_key_check');
  final conflicts=Sqflite.firstIntValue(await database.rawQuery('SELECT count(*) FROM sync_conflicts'))??0;
  final docs=await database.query('case_documents',columns:['stored_name','byte_size','digest']);
  var missing=0,changed=0;
  for(var i=0;i<docs.length;i++){
    if(!active())throw StateError('Check cancelled.');
    progress(i+1,docs.length);
    final row=docs[i];
    try{
      final file=await DocumentStore.resolveStoredFile(owner,row['stored_name'] as String);
      if(!await file.exists()){missing++;continue;}
      final size=await file.length();
      if(size!=row['byte_size']||size>32*1024*1024){changed++;continue;}
      final digest=(await Sha256().hash(await file.readAsBytes())).bytes
        .map((b)=>b.toRadixString(16).padLeft(2,'0')).join();
      if(digest!=row['digest'])changed++;
    }catch(_){changed++;}
  }
  if(!active())throw StateError('Check cancelled.');
  return WorkspaceHealth(sqliteOk:sqliteOk,foreignKeyIssues:foreign.length,
    conflicts:conflicts,documents:docs.length,missing:missing,changed:changed);
}

class SecurityCenterPage extends StatefulWidget{
  const SecurityCenterPage({super.key,required this.database,required this.owner,
    required this.preferences,required this.isCurrent});
  final Database database;
  final String owner;
  final SharedPreferences preferences;
  final bool Function() isCurrent;
  @override State<SecurityCenterPage> createState()=>_SecurityCenterState();
}
class _SecurityCenterState extends State<SecurityCenterPage>{
  WorkspaceHealth? health;
  String status='No integrity check run yet.';
  bool busy=false,cancel=false;
  bool get active=>mounted&&widget.isCurrent();
  Future<void> toggle(bool value)async{
    if(busy||!active)return;
    setState(()=>busy=true);
    try{
      final ok=await widget.preferences.setBool(autoSyncKey(widget.owner),value);
      if(active)setState(()=>status=ok?'Sync preference saved.':'Could not save preference.');
    }catch(_){if(active)setState(()=>status='Could not save preference.');}
    finally{if(active)setState(()=>busy=false);}
  }
  Future<void> inspect()async{
    if(busy||!active)return;
    setState((){busy=true;cancel=false;health=null;status='Checking database integrity…';});
    try{
      final result=await inspectWorkspace(widget.database,widget.owner,
        active:()=>active&&!cancel,progress:(i,n){
          if(active)setState(()=>status='Verifying document $i / $n');
        });
      if(active)setState((){health=result;status='Read-only check completed.';});
    }catch(_){if(active)setState(()=>status=cancel?'Check cancelled.':'Integrity check could not complete.');}
    finally{if(active)setState(()=>busy=false);}
  }
  Widget metric(String title,String value)=>ListTile(title:Text(title),trailing:Text(value));
  @override Widget build(BuildContext context){
    final report=health;
    return PopScope(canPop:!busy,child:Scaffold(
      appBar:AppBar(title:const Text('Security & Sync Center')),
      body:ListView(padding:const EdgeInsets.all(16),children:[
        SwitchListTile(title:const Text('Automatic cloud synchronization'),
          subtitle:const Text('Off: automatic uploads/downloads are paused for this account on this device. Manual Sync now remains available. This does not disable sign-in network requests.'),
          value:autoSyncAllowed(widget.preferences,widget.owner),
          onChanged:busy?null:toggle),
        const Divider(),
        const Text('Cloud sync includes case notes, clients, hearings, drafts, tasks and ledger. Imported document files and OCR indexes remain local.'),
        const SizedBox(height:12),
        FilledButton.icon(onPressed:busy?null:inspect,icon:const Icon(Icons.verified_user_outlined),
          label:const Text('Verify local database & documents')),
        if(busy)...[const LinearProgressIndicator(),
          TextButton(onPressed:()=>setState(()=>cancel=true),child:const Text('Cancel check'))],
        Text(status),
        if(report!=null)Card(child:Column(children:[
          metric('SQLite quick check',report.sqliteOk?'Passed':'Review required'),
          metric('Foreign-key issues',report.foreignKeyIssues.toString()),
          metric('Stored sync conflicts',report.conflicts.toString()),
          metric('Managed documents',report.documents.toString()),
          metric('Missing files',report.missing.toString()),
          metric('Changed / unreadable files',report.changed.toString()),
        ])),
        const Divider(),
        const Text('Backup and update safety',style:TextStyle(fontWeight:FontWeight.bold)),
        const Text('Use Encrypted backup to export records and managed documents. Keep the passphrase separately and verify recovery before changing APK signing keys. Do not uninstall to update without a verified backup.'),
        const SizedBox(height:12),
        const Text('Application PIN and secure token storage do not encrypt the live SQLite database, OCR index or document files. Use device encryption, a strong screen lock and a trusted storage location. The local health check is not a cloud security certification.'),
      ]),
    ));
  }
}
"""

TEST=r"""import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:adv_sahil_os/security_center.dart';

void main(){
  TestWidgetsFlutterBinding.ensureInitialized();
  test('sync opt-out is owner scoped and does not change the default',()async{
    SharedPreferences.setMockInitialValues({});
    final prefs=await SharedPreferences.getInstance();
    expect(autoSyncAllowed(prefs,'a'),isTrue);
    expect(autoSyncAllowed(prefs,null),isFalse);
    await prefs.setBool(autoSyncKey('a'),false);
    expect(autoSyncAllowed(prefs,'a'),isFalse);
    expect(autoSyncAllowed(prefs,'b'),isTrue);
  });
  test('read-only health check reports unresolved conflicts and preserves rows',()async{
    sqfliteFfiInit();
    final db=await databaseFactoryFfiNoIsolate.openDatabase(inMemoryDatabasePath);
    try{
      await db.execute('CREATE TABLE sync_conflicts(id TEXT PRIMARY KEY)');
      await db.execute('CREATE TABLE case_documents(stored_name TEXT,byte_size INTEGER,digest TEXT)');
      await db.insert('sync_conflicts',{'id':'test'});
      final result=await inspectWorkspace(db,'a',active:()=>true,progress:(_,_) {});
      expect(result.sqliteOk,isTrue);
      expect(result.foreignKeyIssues,0);
      expect(result.conflicts,1);
      expect(result.documents,0);
      expect((await db.query('sync_conflicts')).length,1);
    }finally{await db.close();}
  });
}
"""

def once(s,a,b):
    if s.count(a)!=1:
        raise SystemExit('Unexpected security anchor: '+a.strip()[:100])
    return s.replace(a,b,1)

def apply(root):
    main=root/'lib/main.dart'
    s=main.read_text(encoding='utf-8')
    s=once(s,"import 'annexure_compiler.dart';","import 'annexure_compiler.dart';\nimport 'security_center.dart';")
    s=once(s,"    if (widget.enableAutoSync &&","    if (widget.enableAutoSync &&\n        autoSyncAllowed(prefs, owner) &&")
    s=once(s,"""                                  moduleTile(
                                    'Encrypted backup',""","""                                  moduleTile(
                                    'Security & Sync Center',
                                    Icons.security,
                                    securityCenter,
                                  ),
                                  moduleTile(
                                    'Encrypted backup',""")
    s=once(s,"  Future<void> annexureCompiler() async {","""  Future<void> securityCenter() async {
    if (editing || syncing || leaving || owner == null) return;
    final expectedOwner = owner!;
    editing = true;
    try {
      await Navigator.of(context).push(MaterialPageRoute(builder: (_) =>
        SecurityCenterPage(database: db, owner: expectedOwner, preferences: prefs,
          isCurrent: () => owner == expectedOwner && !sessionClosing)));
    } finally {
      editing = false;
      if (mounted) autoSync();
    }
  }

  Future<void> annexureCompiler() async {""")
    main.write_text(s,encoding='utf-8')
    engine=root/'lib/sync_engine.dart'
    s=engine.read_text(encoding='utf-8')
    s=once(s,"""      final current = await _current(transaction, entity, id);
      if (!sameSyncRecord(current, expectedLocal, entity.fields)) return false;""","""      final current = await _current(transaction, entity, id);
      _checkSession();
      if (!sameSyncRecord(current, expectedLocal, entity.fields)) return false;""")
    s=once(s,"""      await _clearConflict(transaction, entity, id);
      return true;""","""      await _clearConflict(transaction, entity, id);
      _checkSession();
      return true;""")
    s=once(s,"""        snapshot[entity.localId] as String,
      );
    });""","""        snapshot[entity.localId] as String,
      );
      _checkSession();
    });""")
    engine.write_text(s,encoding='utf-8')
    (root/'lib/security_center.dart').write_text(DART,encoding='utf-8')
    (root/'test/security_center_test.dart').write_text(TEST,encoding='utf-8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    apply(parser.parse_args().source)
