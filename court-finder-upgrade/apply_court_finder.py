"""Native eCourts watchlist and official search bridge. No CAPTCHA automation."""
from pathlib import Path
import argparse

DART=r"""import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:file_picker/file_picker.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'glass_choice.dart';
import 'ui.dart';

const districtCnrUrl='https://services.ecourts.gov.in/ecourtindia_v6/';
const districtStatusUrl='https://services.ecourts.gov.in/ecourtindia_v6/casestatus/';
const highCourtUrl='https://hcservices.ecourts.gov.in/hcservices/main.php';
final _cnr=RegExp(r'^[A-Z]{4}[0-9]{12}$');
String? normalizeCnr(String value){
  final s=value.trim().toUpperCase().replaceAll(RegExp(r'[\s-]'),'');
  return _cnr.hasMatch(s)?s:null;
}
List<String> extractCnrs(String value){
  final matches=RegExp(r'(?<![A-Za-z0-9])[A-Za-z]{4}[0-9]{12}(?![A-Za-z0-9])').allMatches(value);
  return matches.map((m)=>m.group(0)!.toUpperCase()).toSet().toList();
}
class CourtWatch {
  const CourtWatch(this.cnr,{this.title='',this.matterId});
  final String cnr,title;
  final String? matterId;
  Map<String,Object?> toJson()=>{'cnr':cnr,'title':title,'matterId':matterId};
  static CourtWatch? decode(String value){
    try{
      final j=jsonDecode(value) as Map<String,dynamic>;
      final c=normalizeCnr(j['cnr'] as String);
      if(c==null)return null;
      return CourtWatch(c,title:(j['title'] as String?)??'',matterId:j['matterId'] as String?);
    }catch(_){return null;}
  }
}
List<CourtWatch> mergeWatch(List<CourtWatch> old,Iterable<String> cnrs){
  final map={for(final r in old)r.cnr:r};
  for(final raw in cnrs){
    final c=normalizeCnr(raw);
    if(c!=null)map.putIfAbsent(c,()=>CourtWatch(c));
  }
  return map.values.toList();
}
class CourtFinderPage extends StatefulWidget{
  const CourtFinderPage({super.key,required this.owner,required this.prefs,required this.matters,
    required this.isCurrent,required this.searchOfficial,required this.openMatter});
  final String owner;
  final SharedPreferences prefs;
  final List<Map<String,Object?>> matters;
  final bool Function() isCurrent;
  final Future<void> Function(String url,String? cnr,Future<void> Function(String) save) searchOfficial;
  final ValueChanged<Map<String,Object?>> openMatter;
  @override State<CourtFinderPage> createState()=>_CourtFinderState();
}
class _CourtFinderState extends State<CourtFinderPage>{
  final input=TextEditingController(),filter=TextEditingController();
  List<CourtWatch> saved=[];
  bool busy=false;
  String mode='cnr';
  String get key=>'ecourt_watchlist_'+widget.owner;
  bool get active=>mounted&&widget.isCurrent();
  @override void initState(){
    super.initState();
    saved=(widget.prefs.getStringList(key)??[]).map(CourtWatch.decode).whereType<CourtWatch>().toList();
  }
  @override void dispose(){input.dispose();filter.dispose();super.dispose();}
  void message(String value){if(active)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(value)));}
  Future<void> persist(List<CourtWatch> records)async{
    if(!active)throw StateError('Workspace unavailable');
    if(records.length>10000)throw StateError('Watchlist limit reached');
    final ok=await widget.prefs.setStringList(key,records.map((r)=>jsonEncode(r.toJson())).toList());
    if(!ok)throw StateError('Could not save watchlist');
    if(active)setState(()=>saved=records);
  }
  Future<void> add(String raw)async{
    final cnr=normalizeCnr(raw);
    if(cnr==null){message('Enter a valid 16-character CNR.');return;}
    try{await persist(mergeWatch(saved,[cnr]));message('Saved '+cnr);}
    catch(_){message('Could not save case.');}
  }
  Future<void> search(String url,[String? cnr])async{
    if(busy||!active)return;
    setState(()=>busy=true);
    try{await widget.searchOfficial(url,cnr,add);}
    catch(_){message('Court search unavailable.');}
    finally{if(active)setState(()=>busy=false);}
  }
  Future<void> importText(String value)async{
    final codes=extractCnrs(value);
    if(codes.isEmpty){message('No valid CNR numbers found in this export.');return;}
    final existing=saved.map((r)=>r.cnr).toSet();
    final fresh=codes.where((c)=>!existing.contains(c)).toList();
    final selected=await showDialog<List<String>>(context:context,builder:(ctx){
      final choices=fresh.toSet();
      return StatefulBuilder(builder:(ctx,update)=>AlertDialog(
        title:Text('Review '+codes.length.toString()+' CNRs'),
        content:SizedBox(width:480,height:340,child:Column(children:[
          Text(fresh.length.toString()+' new · '+(codes.length-fresh.length).toString()+' already saved. Only CNRs are imported; court details must be verified.'),
          CheckboxListTile(title:const Text('Select all new cases'),value:fresh.isNotEmpty&&choices.length==fresh.length,
            onChanged:(v)=>update((){choices.clear();if(v==true)choices.addAll(fresh);})),
          Expanded(child:ListView.builder(itemCount:fresh.length,itemBuilder:(ctx,i)=>CheckboxListTile(
            title:Text(fresh[i]),value:choices.contains(fresh[i]),onChanged:(v)=>update((){
              if(v==true){choices.add(fresh[i]);}else{choices.remove(fresh[i]);}
            })))),
        ])),
        actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),
          FilledButton(onPressed:choices.isEmpty?null:()=>Navigator.pop(ctx,choices.toList()),
            child:Text('Import '+choices.length.toString()))],
      ));
    });
    if(!active||selected==null)return;
    await persist(mergeWatch(saved,selected));
    message('Imported '+selected.length.toString()+' new cases. Existing records retained.');
  }
  Future<void> importFile()async{
    if(busy||!active)return;
    setState(()=>busy=true);
    try{
      final picked=await FilePicker.platform.pickFiles(type:FileType.custom,allowedExtensions:['txt','json','csv'],withData:false);
      if(picked==null||!active)return;
      final item=picked.files.single;
      if(item.size>5*1024*1024||item.path==null)throw const FormatException('Choose a local export under 5 MB.');
      final bytes=await File(item.path!).readAsBytes();
      if(bytes.length>5*1024*1024)throw const FormatException('File too large.');
      String value;
      if(bytes.length>=2&&((bytes[0]==255&&bytes[1]==254)||(bytes[0]==254&&bytes[1]==255))){
        final little=bytes[0]==255;
        value=String.fromCharCodes([for(var i=2;i+1<bytes.length;i+=2)little?bytes[i]+256*bytes[i+1]:256*bytes[i]+bytes[i+1]]);
      }else{value=utf8.decode(bytes,allowMalformed:false);}
      if(active)await importText(value);
    }on FormatException catch(e){message(e.message);}
    catch(_){message('Could not read or import the export. Original file unchanged.');}
    finally{if(active)setState(()=>busy=false);}
  }
  Future<void> paste()async{
    final c=TextEditingController();
    final text=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('Paste CNR list'),content:TextField(controller:c,maxLines:6,maxLength:200000,
        decoration:const InputDecoration(hintText:'Paste CNR numbers from your list')),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),
        FilledButton(onPressed:()=>Navigator.pop(ctx,c.text),child:const Text('Review'))]));
    c.dispose();
    if(text!=null&&active){try{await importText(text);}catch(_){message('Import failed.');}}
  }
  Future<void> edit(CourtWatch row)async{
    final c=TextEditingController(text:row.title);
    final title=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(
      title:Text(row.cnr),content:TextField(controller:c,maxLength:180,decoration:const InputDecoration(labelText:'Your case label')),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),
        FilledButton(onPressed:()=>Navigator.pop(ctx,c.text.trim()),child:const Text('Save'))]));
    c.dispose();
    if(title==null||!active)return;
    try{await persist([for(final r in saved)r.cnr==row.cnr?CourtWatch(r.cnr,title:title,matterId:r.matterId):r]);}
    catch(_){message('Could not save label.');}
  }
  Future<void> link(CourtWatch row)async{
    final options={'':'Unlink',for(final m in widget.matters)m['id'].toString():[m['number'],m['title']].join(' · ')};
    final chosen=await showGlassChoice<String>(context,title:'Link to existing office matter',options:options,selected:row.matterId??'');
    if(chosen==null||!active)return;
    try{await persist([for(final r in saved)r.cnr==row.cnr?CourtWatch(r.cnr,title:r.title,matterId:chosen.isEmpty?null:chosen):r]);}
    catch(_){message('Could not link matter.');}
  }
  Future<void> remove(CourtWatch row)async{
    final yes=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Remove saved CNR?'),
      content:const Text('Your office matter and its documents will not be deleted.'),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),
        FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Remove'))]));
    if(yes==true&&active){try{await persist(saved.where((r)=>r.cnr!=row.cnr).toList());}catch(_){message('Removal failed.');}}
  }
  Future<void> export()async{
    try{
      final bytes=utf8.encode(saved.map((r)=>r.cnr).join('\n'));
      final target=await FilePicker.platform.saveFile(fileName:'AdvSahil-CNR-list.txt',bytes:Uint8List.fromList(bytes));
      if(target==null)return;
      if(Platform.isWindows)await File(target).writeAsBytes(bytes,flush:true);
      message('CNR list exported. This is not an official eCourts backup format.');
    }catch(_){message('Export failed.');}
  }
  @override Widget build(BuildContext context){
    final q=filter.text.trim().toLowerCase();
    final visible=saved.where((r)=>(r.cnr+' '+r.title).toLowerCase().contains(q)).toList();
    const modes={'cnr':'CNR number','case':'Case number / filing number','party':'Party name','advocate':'Advocate / bar registration / date list','fir':'FIR number','act':'Act / case type','high':'High Court search'};
    final byId={for(final m in widget.matters)m['id'].toString():m};
    return Scaffold(appBar:AppBar(title:const Text('Court Case Finder'),actions:[
      IconButton(onPressed:busy?null:export,icon:const Icon(Icons.file_download_outlined),tooltip:'Export saved CNR list')]),
      body:WorkspaceBackground(child:ListView(padding:const EdgeInsets.all(16),children:[
        GlassPanel(child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
          Text('Find a court case',style:Theme.of(context).textTheme.headlineSmall),
          const SizedBox(height:8),
          GlassChoiceField<String>(label:'Search method',options:modes,value:mode,onChanged:busy?null:(v)=>setState(()=>mode=v)),
          if(mode=='cnr')...[
            const SizedBox(height:10),TextField(controller:input,enabled:!busy,textCapitalization:TextCapitalization.characters,
              decoration:const InputDecoration(labelText:'16-character CNR',prefixIcon:Icon(Icons.search))),
            const SizedBox(height:8),Wrap(spacing:8,children:[
              FilledButton.icon(onPressed:busy?null:(){
                final c=normalizeCnr(input.text);
                if(c==null){message('Enter a valid CNR.');return;}
                search(districtCnrUrl,c);
              },icon:const Icon(Icons.search),label:const Text('Search court')),
              OutlinedButton.icon(onPressed:busy?null:()=>add(input.text),icon:const Icon(Icons.bookmark_add_outlined),label:const Text('Save CNR')),
            ]),
          ]else...[
            const SizedBox(height:8),Text('Choose '+modes[mode]!+' on the official court search screen. Select court and enter CAPTCHA there.'),
            FilledButton.icon(onPressed:busy?null:()=>search(mode=='high'?highCourtUrl:districtStatusUrl),
              icon:const Icon(Icons.search),label:const Text('Search official court')),
          ],
          const Text('Live details are shown by the official court service, not fetched by an automatic API.'),
        ])),
        const SizedBox(height:18),
        Text('My saved cases · '+saved.length.toString(),style:Theme.of(context).textTheme.titleLarge),
        const SizedBox(height:8),Wrap(spacing:8,runSpacing:8,children:[
          FilledButton.tonalIcon(onPressed:busy?null:importFile,icon:const Icon(Icons.file_upload_outlined),label:const Text('Import myCases.txt')),
          OutlinedButton.icon(onPressed:busy?null:paste,icon:const Icon(Icons.content_paste),label:const Text('Paste CNRs')),
        ]),
        const SizedBox(height:10),TextField(controller:filter,onChanged:(_)=>setState((){}),decoration:const InputDecoration(labelText:'Search saved cases')),
        const SizedBox(height:10),
        if(visible.isEmpty)const Text('No matching saved cases. Import your eCourts export or save a CNR.'),
        for(final r in visible)Card(child:Padding(padding:const EdgeInsets.all(10),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text(r.title.isEmpty?r.cnr:r.title,style:Theme.of(context).textTheme.titleMedium),
          if(r.title.isNotEmpty)Text(r.cnr),
          Text(byId.containsKey(r.matterId)?'Linked: '+byId[r.matterId]!['number'].toString():'Not linked to an office matter'),
          Wrap(spacing:4,children:[
            TextButton.icon(onPressed:busy?null:()=>search(districtCnrUrl,r.cnr),icon:const Icon(Icons.refresh),label:const Text('View court record')),
            TextButton(onPressed:busy?null:()=>link(r),child:const Text('Link matter')),
            if(byId.containsKey(r.matterId))TextButton(onPressed:busy?null:()=>widget.openMatter(byId[r.matterId]!),child:const Text('Open matter')),
            IconButton(onPressed:busy?null:()=>edit(r),icon:const Icon(Icons.edit_outlined),tooltip:'Edit label'),
            IconButton(onPressed:busy?null:()=>remove(r),icon:const Icon(Icons.delete_outline),tooltip:'Remove saved CNR'),
          ]),
        ]))),
        const Text('Saved CNRs and links are local to this account on this device. Import does not overwrite your existing matters or confirm hearing dates.'),
      ])));
  }
}
"""

TEST=r"""import 'package:flutter_test/flutter_test.dart';
import 'package:adv_sahil_os/court_finder.dart';
void main(){
  test('extract official export identifiers without duplicates or partial IDs',(){
    expect(extractCnrs('{"cnr":"MHAU019999992015"}\nmhau019999992015, MHNS010012342026 XMHNS010012342026'),['MHAU019999992015','MHNS010012342026']);
    expect(normalizeCnr('mhau-019999992015'),'MHAU019999992015');
    expect(normalizeCnr('invalid'),isNull);
  });
  test('merge keeps user labels and matter links',(){
    final rows=mergeWatch([const CourtWatch('MHAU019999992015',title:'Existing',matterId:'m1')],['MHAU019999992015','MHNS010012342026']);
    expect(rows.length,2);
    expect(rows.first.title,'Existing');
    expect(rows.first.matterId,'m1');
  });
}
"""

BRIDGE=r"""  Future<void> courtFinder() async {
    if(editing||syncing||leaving||owner==null||privacyLocked.value)return;
    final expectedOwner=owner!;
    final guard=currentSessionGuard();
    editing=true;
    try{
      await Navigator.push(context,MaterialPageRoute(builder:(_)=>CourtFinderPage(
        owner:expectedOwner,prefs:prefs,matters:rows,isCurrent:guard,
        openMatter:(row)async{
          if(!guard()||!mounted)return;
          await Navigator.push(context,MaterialPageRoute(builder:(_)=>Detail(id:row['id'].toString())));
          if(mounted)await refresh();
        },
        searchOfficial:(url,cnr,save)async{
          if(!guard()||!mounted)return;
          await Navigator.push(context,MaterialPageRoute(builder:(_)=>PortalPage(
            db:db,owner:expectedOwner,privacyLock:privacyLocked,isCurrent:guard,
            initialUrl:url,initialCnr:cnr,onSaveCnr:save)));
        },
      )));
      if(mounted)await refresh();
    }finally{
      editing=false;
      if(mounted)autoSync();
    }
  }

"""

CAPTURE=r"""  bool get officialCasePage {
    final u=Uri.tryParse(current?.url??'');
    return u?.scheme=='https'&&{'services.ecourts.gov.in','hcservices.ecourts.gov.in'}.contains(u?.host);
  }

  Future<void> saveCourtCnr() async {
    if(!officialCasePage||widget.onSaveCnr==null||widget.privacyLock?.value==true||
        !(widget.isCurrent?.call()??true))return;
    try{
      final value=await current?.controller?.evaluateJavascript(source:
        'document.body ? document.body.innerText.slice(0, 200000) : ""');
      if(!mounted||!officialCasePage||widget.privacyLock?.value==true||!(widget.isCurrent?.call()??true))return;
      final ids=RegExp(r'(?<![A-Za-z0-9])[A-Z]{4}[0-9]{12}(?![A-Za-z0-9])',caseSensitive:false)
        .allMatches(value?.toString()??'').map((m)=>m.group(0)!.toUpperCase()).toSet().toList();
      if(ids.isEmpty){message('Open case history first, or copy the CNR into Case Finder.');return;}
      final chosen=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(
        title:const Text('Save court CNR'),
        content:SizedBox(width:400,child:ListView(shrinkWrap:true,children:[
          const Text('Choose the actual CNR displayed in the case record.'),
          for(final id in ids.take(100))ListTile(title:Text(id),onTap:()=>Navigator.pop(ctx,id)),
        ])),
        actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel'))]));
      if(chosen!=null&&mounted&&officialCasePage&&widget.privacyLock?.value!=true&&(widget.isCurrent?.call()??true)){
        await widget.onSaveCnr!(chosen);
        message('CNR sent to saved cases.');
      }
    }catch(_){message('Could not capture a CNR. Copy it manually.');}
  }

"""

def once(s,a,b):
    if s.count(a)!=1:raise SystemExit('Unexpected court finder anchor: '+a[:120])
    return s.replace(a,b,1)

def apply(root):
    main=root/'lib/main.dart'
    s=main.read_text(encoding='utf-8')
    s=once(s,"import 'workspace_v2.dart';","import 'workspace_v2.dart';\nimport 'court_finder.dart';")
    s=once(s,"  Future<void> quickHearing(Map<String,Object?> row) async {",BRIDGE+"  Future<void> quickHearing(Map<String,Object?> row) async {")
    s=once(s,"          DeskAction('Court browser','Official portals in the private browser',Icons.language,blocked?null:portals),",
      "          DeskAction('Court Case Finder','CNR search, saved cases and eCourts import',Icons.manage_search,blocked?null:courtFinder),\n          DeskAction('Court browser','Official portals in the private browser',Icons.language,blocked?null:portals),")
    main.write_text(s,encoding='utf-8')
    ui=root/'lib/workspace_v2.dart'
    s=ui.read_text(encoding='utf-8')
    s=once(s,"['Drafting studio','Documents','Office tasks and accounts','Court browser']","['Court Case Finder','Drafting studio','Documents','Office tasks and accounts']")
    ui.write_text(s,encoding='utf-8')
    portal=root/'lib/portals.dart'
    s=portal.read_text(encoding='utf-8')
    s=once(s,"    this.privacyLock,\n    this.isCurrent,","    this.privacyLock,\n    this.isCurrent,\n    this.initialUrl,\n    this.initialCnr,\n    this.onSaveCnr,")
    s=once(s,"  final bool Function()? isCurrent;","  final bool Function()? isCurrent;\n  final String? initialUrl, initialCnr;\n  final Future<void> Function(String)? onSaveCnr;")
    s=once(s,"          ready = true;\n          tabs.add(_PortalTab(PortalPage.links.values.first));","          ready = true;\n          tabs.add(_PortalTab(widget.initialUrl ?? PortalPage.links.values.first));")
    s=once(s,"  Future<void> bookmark() async {",CAPTURE+"  Future<void> bookmark() async {")
    s=once(s,"        title: const Text('Court browser'),\n        actions: [","        title: const Text('Court browser'),\n        actions: [\n          if(widget.onSaveCnr!=null)IconButton(onPressed:officialCasePage?saveCourtCnr:null,icon:const Icon(Icons.bookmark_add_outlined),tooltip:'Save case CNR'),")
    # A visible copy control is reliable across portal UI changes. No form or CAPTCHA automation.
    s=once(s,"                if (downloading)\n                  const LinearProgressIndicator()","                if(widget.initialCnr!=null) MaterialBanner(content:Text('CNR: '+widget.initialCnr!),actions:[TextButton(onPressed:() async { await Clipboard.setData(ClipboardData(text:widget.initialCnr!)); if(mounted)message('CNR copied. Paste into court search.'); },child:const Text('Copy CNR'))]),\n                if (downloading)\n                  const LinearProgressIndicator()")
    s=once(s,"import 'package:flutter/material.dart';","import 'package:flutter/material.dart';\nimport 'package:flutter/services.dart';")
    portal.write_text(s,encoding='utf-8')
    (root/'lib/court_finder.dart').write_text(DART,encoding='utf-8')
    (root/'test/court_finder_test.dart').write_text(TEST,encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    apply(p.parse_args().source)
