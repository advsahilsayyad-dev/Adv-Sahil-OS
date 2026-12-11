"""Working provider API client, editable OCR review and DOCX-first drafting workflow."""
from pathlib import Path
import argparse

API=r"""import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'history_pdf.dart';
import 'exports.dart';
 
typedef CourtData=Map<String,dynamic>;
CourtData objectMap(Object? value)=>value is Map?Map<String,dynamic>.from(value):<String,dynamic>{};
String valueText(Object? v)=>v is String?v:v is num?v.toString():'';
List<CourtData> objectList(Object? v)=>v is List?v.whereType<Map>().map(objectMap).toList():[];
String names(Object? v)=>v is List?v.whereType<String>().join(', '):'';
String courtTitle(CourtData c)=>[names(c['petitioners']),names(c['respondents'])].where((s)=>s.isNotEmpty).join(' vs ');
String validCnr(String raw){
  final c=raw.trim().toUpperCase().replaceAll(RegExp(r'[\s-]'),'');
  if(!RegExp(r'^[A-Z]{4}[0-9]{12}$').hasMatch(c))throw const FormatException('Enter a valid 16-character CNR.');
  return c;
}
class CourtSnapshot{
  CourtSnapshot(this.cnr,this.caseData,this.modified,this.fetched);
  final String cnr,modified,fetched;
  final CourtData caseData;
  factory CourtSnapshot.fromResponse(String cnr,Object? raw){
    final data=objectMap(objectMap(raw)['data']),c=objectMap(data['courtCaseData']),entity=objectMap(data['entityInfo']);
    if(c.isEmpty||valueText(c['cnr']).toUpperCase()!=validCnr(cnr))throw const FormatException('Provider returned an invalid or different case identity.');
    // Keep case metadata only; large embedded orders and other unrelated records are not cached.
    final kept=<String,dynamic>{for(final k in ['cnr','caseType','caseTypeRaw','caseStatus','courtName','registrationNumber','filingNumber','filingDate','registrationDate','nextHearingDate','decisionDate','petitioners','respondents','petitionerAdvocates','respondentAdvocates','judges','businessOnDateEntries','historyOfCaseHearings','interimOrders','judgmentOrders','hearingCount','orderCount'])if(c.containsKey(k))k:c[k]};
    return CourtSnapshot(cnr,kept,valueText(entity['dateModified']),DateTime.now().toUtc().toIso8601String());
  }
  Map<String,dynamic> toJson()=>{'cnr':cnr,'case':caseData,'modified':modified,'fetched':fetched};
  factory CourtSnapshot.fromCache(Object? raw){
    final m=objectMap(raw),c=objectMap(m['case']),cnr=validCnr(valueText(m['cnr']));
    if(valueText(c['cnr']).toUpperCase()!=cnr)throw const FormatException('Invalid saved court record.');
    return CourtSnapshot(cnr,c,valueText(m['modified']),valueText(m['fetched']));
  }
  List<HistoryRow> get history{
    final result=<HistoryRow>[],seen=<String>{};
    void add(String date,String business,String next,String purpose){
      if(date.isEmpty)return;
      final key=jsonEncode([date,business,next,purpose]);
      if(seen.add(key))result.add({'hearing_date':date,'proceedings':business,'next_date':next,'stage':purpose});
    }
    final business=objectList(caseData['businessOnDateEntries']);
    for(final row in business){
      add(valueText(row['date']),valueText(row['business']),valueText(row['nextHearingDate']),valueText(row['nextPurpose']));
    }
    for(final row in objectList(caseData['historyOfCaseHearings'])){
      final date=valueText(row['businessOnDate']),next=valueText(row['hearingDate']),purpose=valueText(row['purposeOfListing']);
      if(!business.any((b)=>valueText(b['date'])==date&&valueText(b['nextHearingDate'])==next)){
        add(date,'Proceedings text not supplied by provider.',next,purpose);
      }
    }
    return chronologicalHistory(result);
  }
  HistoryRow get matter=>{'number':[valueText(caseData['caseType']),valueText(caseData['registrationNumber']),cnr].where((s)=>s.isNotEmpty).join(' '),
    'title':courtTitle(caseData),'court':valueText(caseData['courtName'])};
}
class CourtProvider{
  CourtProvider(this.token);
  final String token;
  Future<CourtData> get(String path,[Map<String,String>? query])async{
    if(!token.startsWith('eci_live_')||token.length>256)throw const FormatException('Enter your Partner API token first.');
    final client=HttpClient()..connectionTimeout=const Duration(seconds:20);
    try{
      final uri=Uri.https('webapi.ecourtsindia.com','/api/partner/'+path,query);
      final request=await client.getUrl(uri).timeout(const Duration(seconds:25));
      request.followRedirects=false;
      request.headers.set(HttpHeaders.authorizationHeader,'Bearer '+token);
      request.headers.set(HttpHeaders.acceptHeader,'application/json');
      final response=await request.close().timeout(const Duration(seconds:45));
      if(response.statusCode!=200){
        final code=response.statusCode;
        throw FormatException(switch(code){
          401||403=>'API key rejected or endpoint not permitted.',
          402=>'API credit balance or billing access unavailable.',
          404=>'Case not found in provider index; not proof that the case does not exist.',
          429=>'Provider rate limit reached. Retry manually later.',
          _=>'Court provider returned HTTP '+code.toString(),
        });
      }
      final bytes=<int>[];
      await for(final chunk in response.timeout(const Duration(seconds:30))){
        if(bytes.length+chunk.length>32*1024*1024)throw const FormatException('Provider response exceeds 32 MB.');
        bytes.addAll(chunk);
      }
      final result=objectMap(jsonDecode(utf8.decode(bytes)));
      if(result['data'] is! Map)throw const FormatException('Unexpected court provider response.');
      return result;
    }finally{client.close(force:true);}
  }
  Future<CourtSnapshot> caseByCnr(String cnr)async{
    final c=validCnr(cnr);
    return CourtSnapshot.fromResponse(c,await get('case/'+c));
  }
  Future<List<CourtData>> search(String mode,String text,String court,int page)async{
    if(!['litigants','advocates','query'].contains(mode)||text.trim().length<3)throw const FormatException('Enter at least three search characters.');
    final data=objectMap((await get('v2/search',{mode:text.trim(),'page':page.toString(),'pageSize':'20',
      if(court.trim().isNotEmpty)'courtCodes':court.trim().toUpperCase()}))['data']);
    return objectList(data['results']);
  }
}

class CourtDataPage extends StatefulWidget{
  const CourtDataPage({super.key,required this.owner,required this.prefs,required this.isCurrent,required this.saveCnr,this.initialCnr});
  final String owner;
  final SharedPreferences prefs;
  final bool Function() isCurrent;
  final Future<void> Function(String) saveCnr;
  final String? initialCnr;
  @override State<CourtDataPage> createState()=>_CourtDataState();
}
class _CourtDataState extends State<CourtDataPage>{
  static const secure=FlutterSecureStorage();
  final input=TextEditingController(),court=TextEditingController();
  String mode='cnr',status='Configure your own API token to fetch actual case data.';
  String? token;
  bool busy=false;
  int page=1;
  CourtSnapshot? current;
  List<CourtData> results=[];
  List<CourtSnapshot> cache=[];
  bool get active=>mounted&&widget.isCurrent();
  String get tokenKey=>'court_provider_token_'+widget.owner;
  String get cacheKey=>'court_provider_snapshots_'+widget.owner;
  @override void initState(){
    super.initState();input.text=widget.initialCnr??'';load();
  }
  Future<void> load()async{
    try{
      final key=await secure.read(key:tokenKey);
      final list=<CourtSnapshot>[];
      for(final raw in widget.prefs.getStringList(cacheKey)??[]){
        try{list.add(CourtSnapshot.fromCache(jsonDecode(raw)));}catch(_){/* Invalid cache item omitted. */}
      }
      if(active)setState((){token=key;cache=list;status=key==null?'No API key configured.':'API key stored on this device. No request made yet.';
        if(widget.initialCnr!=null){for(final c in list){if(c.cnr==widget.initialCnr){current=c;break;}}}});
    }catch(_){if(active)setState(()=>status='Secure storage unavailable.');}
  }
  @override void dispose(){input.dispose();court.dispose();super.dispose();}
  Future<void> configure()async{
    final controller=TextEditingController();
    final key=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('eCourtsIndia Partner API'),
      content:Column(mainAxisSize:MainAxisSize.min,children:[
        const Text('Third-party court data provider, not a government API. Requests may consume credits. Enter your own token. No automatic billing or polling.'),
        TextField(controller:controller,obscureText:true,autocorrect:false,enableSuggestions:false,decoration:const InputDecoration(labelText:'API token')),
      ]),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),
        TextButton(onPressed:()=>Navigator.pop(ctx,''),child:const Text('Remove key')),
        FilledButton(onPressed:()=>Navigator.pop(ctx,controller.text.trim()),child:const Text('Save'))]));
    controller.clear();controller.dispose();
    if(key==null||!active)return;
    if(key.isNotEmpty&&(!key.startsWith('eci_live_')||key.length>256)){setState(()=>status='Invalid API token format.');return;}
    try{
      if(key.isEmpty){await secure.delete(key:tokenKey);}else{await secure.write(key:tokenKey,value:key);}
      if(active)setState((){token=key.isEmpty?null:key;status=key.isEmpty?'API key removed.':'API key saved. Make a test request using a real CNR.';});
    }catch(_){if(active)setState(()=>status='Could not store API token.');}
  }
  Future<bool> confirm()async{
    if(token==null){await configure();return false;}
    final yes=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('Request court data?'),content:const Text('This sends your search or CNR to eCourtsIndia and may consume API credits. Provider data can be delayed. No private case notes are sent.'),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Request'))]));
    return yes==true&&active;
  }
  Future<void> request({String? cnr,int requestedPage=1})async{
    if(busy||!active)return;
    if(!await confirm()||!active||token==null)return;
    setState(()=>busy=true);
    try{
      final provider=CourtProvider(token!);
      if(cnr!=null||mode=='cnr'){
        final record=await provider.caseByCnr(cnr??input.text);
        if(active)setState((){current=record;results=[];status='Received case record. Check source freshness before relying on it.';});
      }else{
        final list=await provider.search(mode,input.text,court.text,requestedPage);
        if(active)setState((){current=null;results=list;page=requestedPage;status=list.length.toString()+' results on page '+page.toString();});
      }
    }on FormatException catch(e){if(active)setState(()=>status=e.message);}
    catch(_){if(active)setState(()=>status='Court request failed or timed out. Saved records are retained.');}
    finally{if(active)setState(()=>busy=false);}
  }
  Future<void> saveRecord()async{
    final record=current;
    if(record==null||busy||!active)return;
    setState(()=>busy=true);
    try{
      final next=[record,...cache.where((c)=>c.cnr!=record.cnr)];
      if(next.length>200)throw const FormatException('Offline cache limit: 200 cases. Remove a saved snapshot first.');
      final encoded=next.map((c)=>jsonEncode(c.toJson())).toList();
      if(encoded.fold<int>(0,(n,s)=>n+s.length)>8*1024*1024)throw const FormatException('Offline court cache is full.');
      if(!await widget.prefs.setStringList(cacheKey,encoded))throw StateError('Cache write failed.');
      if(active){setState(()=>cache=next);await widget.saveCnr(record.cnr);}
      if(active)setState(()=>status='Court record saved offline. Original office matter unchanged.');
    }on FormatException catch(e){if(active)setState(()=>status=e.message);}
    catch(_){if(active)setState(()=>status='Court record could not be fully saved.');}
    finally{if(active)setState(()=>busy=false);}
  }
  Future<void> removeRecord(CourtSnapshot item)async{
    if(busy||!active)return;
    final next=cache.where((r)=>r.cnr!=item.cnr).toList();
    if(await widget.prefs.setStringList(cacheKey,next.map((r)=>jsonEncode(r.toJson())).toList())&&active)setState(()=>cache=next);
  }
  Future<void> exportHistory()async{
    final record=current;
    if(record==null||record.history.isEmpty||busy||!active)return;
    setState(()=>busy=true);
    try{
      final bytes=await makeHistoryPdf(record.matter,record.history,courtSource:true,active:()=>active,
        sourceLabel:'Source: eCourtsIndia provider snapshot; last modified '+(record.modified.isEmpty?'unknown':record.modified));
      if(active&&await saveExport(bytes,'Court-history-'+record.cnr,'pdf')&&active)setState(()=>status='Court history PDF saved.');
    }catch(_){if(active)setState(()=>status='History export failed.');}
    finally{if(active)setState(()=>busy=false);}
  }
  @override Widget build(BuildContext context){
    final record=current,c=record?.caseData??{};
    return PopScope(canPop:!busy,child:Scaffold(appBar:AppBar(title:const Text('Court records'),actions:[
      IconButton(onPressed:busy?null:configure,tooltip:'API credentials',icon:const Icon(Icons.vpn_key_outlined))]),
      body:ListView(padding:const EdgeInsets.all(16),children:[
        Text(token==null?'API not connected':'API key configured · connection verified only after a successful request',style:Theme.of(context).textTheme.titleMedium),
        const Text('Source: eCourtsIndia third-party index. Each online request may use credits. Offline copies stay on this device.'),
        if(token==null)FilledButton(onPressed:configure,child:const Text('Configure API key')),
        DropdownButtonFormField<String>(initialValue:mode,decoration:const InputDecoration(labelText:'Search method'),
          items:const [DropdownMenuItem(value:'cnr',child:Text('CNR number')),DropdownMenuItem(value:'litigants',child:Text('Party name')),DropdownMenuItem(value:'advocates',child:Text('Advocate name')),DropdownMenuItem(value:'query',child:Text('Case keyword / number'))],
          onChanged:busy?null:(v)=>setState(()=>mode=v??'cnr')),
        TextField(controller:input,enabled:!busy,decoration:const InputDecoration(labelText:'CNR or search text')),
        if(mode!='cnr')TextField(controller:court,enabled:!busy,decoration:const InputDecoration(labelText:'Optional court code')),
        FilledButton.icon(onPressed:busy?null:()=>request(),icon:const Icon(Icons.search),label:const Text('Fetch court data')),
        if(busy)const LinearProgressIndicator(),Text(status),
        for(final r in results)Card(child:ListTile(title:Text(courtTitle(r).isEmpty?valueText(r['cnr']):courtTitle(r)),
          subtitle:Text([valueText(r['cnr']),valueText(r['caseStatus']),valueText(r['nextHearingDate'])].join(' · ')),
          onTap:busy?null:()=>request(cnr:valueText(r['cnr'])))),
        if(results.isNotEmpty)Wrap(children:[
          TextButton(onPressed:busy||page<=1?null:()=>request(requestedPage:page-1),child:const Text('Previous page')),
          TextButton(onPressed:busy||results.length<20?null:()=>request(requestedPage:page+1),child:const Text('Next page'))]),
        if(record!=null)...[
          const Divider(),Text(courtTitle(c),style:Theme.of(context).textTheme.headlineSmall),
          SelectableText(record.cnr+' · '+valueText(c['registrationNumber'])),
          Text(valueText(c['courtName'])),
          Text('Status: '+valueText(c['caseStatus'])+' · Next hearing: '+valueText(c['nextHearingDate'])),
          Text('Provider last modified: '+(record.modified.isEmpty?'Unknown':record.modified)),
          Text('Retrieved: '+record.fetched),
          Text('Petitioner advocates: '+names(c['petitionerAdvocates'])),
          Text('Respondent advocates: '+names(c['respondentAdvocates'])),
          Wrap(spacing:8,children:[
            FilledButton.icon(onPressed:busy?null:saveRecord,icon:const Icon(Icons.bookmark_add_outlined),label:const Text('Save case offline')),
            OutlinedButton(onPressed:busy?null:()=>request(cnr:record.cnr),child:const Text('Fetch again')),
            OutlinedButton.icon(onPressed:busy||record.history.isEmpty?null:exportHistory,icon:const Icon(Icons.picture_as_pdf),label:const Text('History PDF')),
          ]),
          Text('Hearing history · '+record.history.length.toString()+' entries',style:Theme.of(context).textTheme.titleLarge),
          for(final h in record.history)ListTile(title:Text(historyText(h,'hearing_date')+' → '+historyText(h,'next_date')),
            subtitle:Text([historyText(h,'proceedings'),historyText(h,'stage')].where((s)=>s.isNotEmpty).join('\n'))),
          Text('Order register',style:Theme.of(context).textTheme.titleLarge),
          for(final order in [...objectList(c['interimOrders']),...objectList(c['judgmentOrders'])])ListTile(
            title:Text(valueText(order['orderDate'])+' · '+valueText(order['orderUrl'])),subtitle:Text(valueText(order['description'])+' '+valueText(order['orderType']))),
          const Text('Order filenames shown; PDF retrieval is not implemented in this screen. Verify against the official court.'),
        ],
        const Divider(),Text('Saved court records · '+cache.length.toString(),style:Theme.of(context).textTheme.titleLarge),
        for(final item in cache)Card(child:ListTile(title:Text(courtTitle(item.caseData).isEmpty?item.cnr:courtTitle(item.caseData)),
          subtitle:Text(item.cnr+' · '+valueText(item.caseData['nextHearingDate'])),
          onTap:busy?null:()=>setState((){current=item;results=[];status='Offline snapshot; no new network request.';}),
          trailing:IconButton(onPressed:busy?null:()=>removeRecord(item),tooltip:'Remove cached copy',icon:const Icon(Icons.delete_outline)))),
      ])));
  }
}
"""

OCR=r"""import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:file_picker/file_picker.dart';
import 'package:path/path.dart' as p;
import 'ocr_search.dart';
import 'exports.dart';

class OcrReviewPage extends StatefulWidget{
  const OcrReviewPage({super.key,required this.isCurrent,required this.language});
  final bool Function() isCurrent;
  final String language;
  @override State<OcrReviewPage> createState()=>_OcrReviewState();
}
class _OcrReviewState extends State<OcrReviewPage>{
  final editor=TextEditingController();
  bool busy=false,cancel=false;
  String status='Select a PDF or image. Nothing is uploaded.';
  String title='Recognized document';
  bool get active=>mounted&&widget.isCurrent();
  @override void dispose(){cancel=true;editor.dispose();super.dispose();}
  Future<void> select()async{
    if(busy||!active)return;
    if(editor.text.isNotEmpty){
      final yes=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
        title:const Text('Replace the current recognition result?'),content:const Text('Save any edited text first.'),
        actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Replace'))]));
      if(yes!=true||!active)return;
    }
    setState((){busy=true;cancel=false;status='Choosing document…';});
    try{
      final result=await FilePicker.platform.pickFiles(type:FileType.custom,allowedExtensions:['pdf','png','jpg','jpeg']);
      if(result==null||!active)return;
      final file=result.files.single;
      if(file.path==null||file.size>32*1024*1024)throw const FormatException('Select a local document under 32 MB.');
      final pages=await extractPages(File(file.path!),p.extension(file.name).toLowerCase(),widget.language,()=>active&&!cancel,
        (i,n){if(active)setState(()=>status='Recognizing page '+i.toString()+' / '+n.toString());});
      if(!active||cancel)return;
      if(pages.every((s)=>s.trim().isEmpty))throw const FormatException('No readable text found. Try a clearer scan or change the language.');
      final body=pages.asMap().entries.map((e)=>'--- Page '+(e.key+1).toString()+' ---\n'+e.value).join('\n\n');
      if(body.length>250000)throw const FormatException('Recognized text too long. Split the source document.');
      setState((){title=p.basenameWithoutExtension(file.name);editor.text=body;status='Recognition complete. Correct names, dates and numbers against the original.';});
    }on FormatException catch(e){if(active)setState(()=>status=e.message);}
    catch(_){if(active)setState(()=>status='Recognition failed. Windows needs installed Tesseract; check the source scan and model.');}
    finally{if(active)setState((){busy=false;if(cancel)status='Cancelled; prior result retained.';});}
  }
  Future<void> exportWord()async{
    if(busy||!active||editor.text.trim().isEmpty)return;
    setState(()=>busy=true);
    try{
      final bytes=createDocx(title:title,body:editor.text,chamber:'OCR working copy - verify with original');
      if(active&&await saveExport(bytes,title+'-OCR','docx')&&active)setState(()=>status='Editable Word document saved.');
    }catch(_){if(active)setState(()=>status='Word export failed.');}
    finally{if(active)setState(()=>busy=false);}
  }
  @override Widget build(BuildContext context)=>PopScope(canPop:!busy,child:Scaffold(
    appBar:AppBar(title:const Text('Scan to editable document')),
    body:Column(children:[
      Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        Text('Recognition language: '+widget.language),
        Wrap(spacing:8,runSpacing:6,children:[
          FilledButton.icon(onPressed:busy?null:select,icon:const Icon(Icons.document_scanner_outlined),label:const Text('Choose PDF / image')),
          OutlinedButton.icon(onPressed:busy||editor.text.isEmpty?null:exportWord,icon:const Icon(Icons.file_download_outlined),label:const Text('Save editable Word')),
          TextButton(onPressed:busy||editor.text.isEmpty?null:()async{if(active)await Clipboard.setData(ClipboardData(text:editor.text));},child:const Text('Copy text')),
        ]),
        if(busy)...[const LinearProgressIndicator(),TextButton(onPressed:()=>setState(()=>cancel=true),child:const Text('Cancel after current page'))],
        Text(status),
      ])),
      Expanded(child:TextField(controller:editor,enabled:!busy,expands:true,maxLines:null,minLines:null,textAlignVertical:TextAlignVertical.top,
        onChanged:(_)=>setState((){}),decoration:const InputDecoration(hintText:'Recognized text appears here for correction',border:OutlineInputBorder()))),
      const Padding(padding:EdgeInsets.all(8),child:Text('Plain-text recognition, not layout-preserving conversion. Original document is unchanged.')),
    ])));
}
"""

TEST=r"""import 'package:flutter_test/flutter_test.dart';
import 'package:adv_sahil_os/court_data.dart';
void main(){
  test('provider data maps actual business separately from next hearing purpose',(){
    final record=CourtSnapshot.fromResponse('MHNS010012342026',{'data':{'courtCaseData':{
      'cnr':'MHNS010012342026','petitioners':['A'],'respondents':['B'],
      'businessOnDateEntries':[{'date':'2026-12-01','business':'Reply filed','nextHearingDate':'2026-12-10','nextPurpose':'Arguments'}],
      'historyOfCaseHearings':[{'businessOnDate':'2026-12-01','hearingDate':'2026-12-10','purposeOfListing':'Arguments'},
        {'businessOnDate':'2026-12-10','hearingDate':'2026-12-20','purposeOfListing':'Order'}]},
      'entityInfo':{'dateModified':'2026-12-10'}}});
    expect(record.history.length,2);
    expect(record.history.first['proceedings'],'Reply filed');
    expect(record.history.first['next_date'],'2026-12-10');
    expect(record.history.last['proceedings'],'Proceedings text not supplied by provider.');
    expect(CourtSnapshot.fromCache(record.toJson()).modified,'2026-12-10');
    expect(()=>CourtSnapshot.fromResponse('MHNS010012342027',{'data':{'courtCaseData':{'cnr':'MHNS010012342026'}}}),throwsFormatException);
  });
}
"""

def once(s,a,b):
    if s.count(a)!=1:raise SystemExit('Unexpected integration anchor: '+a[:100])
    return s.replace(a,b,1)

def apply(root):
    f=root/'lib/court_finder.dart'
    s=f.read_text(encoding='utf-8')
    s=once(s,"import 'ui.dart';","import 'ui.dart';\nimport 'court_data.dart';")
    s=once(s,"  Future<void> search(String url,[String? cnr])async{","""  Future<void> providerPage([String? cnr])async{
    if(busy||!active)return;
    await Navigator.push(context,MaterialPageRoute(builder:(_)=>CourtDataPage(
      owner:widget.owner,prefs:widget.prefs,isCurrent:widget.isCurrent,saveCnr:add,initialCnr:cnr)));
  }
  Future<void> search(String url,[String? cnr])async{""")
    s=once(s,"          Text('Find a court case',style:Theme.of(context).textTheme.headlineSmall),","""          Text('Find a court case',style:Theme.of(context).textTheme.headlineSmall),
          FilledButton.icon(onPressed:busy?null:()=>providerPage(normalizeCnr(input.text)),icon:const Icon(Icons.cloud_download_outlined),
            label:const Text('Direct court data / API search')),
          const Text('Native court records require your eCourtsIndia Partner API key. The official browser below is the free alternative.'),""")
    s=once(s,"            TextButton(onPressed:busy?null:()=>link(r),child:const Text('Link matter')),","""            TextButton.icon(onPressed:busy?null:()=>providerPage(r.cnr),icon:const Icon(Icons.cloud_outlined),label:const Text('Court data / saved history')),
            TextButton(onPressed:busy?null:()=>link(r),child:const Text('Link matter')),""")
    f.write_text(s,encoding='utf-8')
    f=root/'lib/history_pdf.dart'
    s=f.read_text(encoding='utf-8')
    s=once(s,"required bool courtSource,required bool Function() active})async{","required bool courtSource,required bool Function() active,String? sourceLabel})async{")
    s=once(s,"    _paint(c,courtSource?'Source: user-reviewed court history transcription':'Source: personal office hearing diary',left,top,right-left,size:22);","    _paint(c,sourceLabel??(courtSource?'Source: user-reviewed court history transcription':'Source: personal office hearing diary'),left,top,right-left,size:20);")
    f.write_text(s,encoding='utf-8')
    f=root/'lib/ocr_search.dart'
    s=f.read_text(encoding='utf-8')
    s=once(s,"import 'glass_choice.dart';","import 'glass_choice.dart';\nimport 'ocr_review.dart';")
    s=once(s,"      FilledButton.icon(onPressed:busy?null:indexOne","      FilledButton.icon(onPressed:busy?null:() => Navigator.push(context,MaterialPageRoute(builder:(_)=>OcrReviewPage(isCurrent:widget.isCurrent,language:language))),icon:const Icon(Icons.edit_document),label:const Text('Scan / extract editable Word')),\n      FilledButton.icon(onPressed:busy?null:indexOne")
    f.write_text(s,encoding='utf-8')
    f=root/'lib/drafts.dart'
    s=f.read_text(encoding='utf-8')
    s=once(s,"  Future<void> preview() async {","""  Future<void> saveWordWorkingCopy() async {
    if(controller==null||saving)return;
    try{
      final content=snapshot();
      content.validate();
      await save();
      if(!mounted)return;
      final bytes=createDocx(title:content.title,body:content.body,richJson:content.richJson,chamber:widget.chamber);
      if(await saveExport(bytes,content.title,'docx')&&mounted){
        message('Editable DOCX saved. Open it in Word; external changes are not automatically synced into this draft.');
      }
    }on FormatException catch(e){if(mounted)message(e.message);}
    catch(_){if(mounted)message('Word export failed. Your draft is retained.');}
  }

  Future<void> preview() async {""")
    s=once(s,"              if (loadError == null) ...[","""              if (loadError == null) ...[
                IconButton(onPressed:saving?null:saveWordWorkingCopy,tooltip:'Save editable Word working copy',icon:const Icon(Icons.description_outlined)),""")
    s=once(s,"                          constraints: const BoxConstraints(maxWidth: 900),\n                          color: Theme.of(context).colorScheme.surface,","""                          constraints: const BoxConstraints(maxWidth: 794),
                          margin: const EdgeInsets.fromLTRB(12,12,12,0),
                          decoration: BoxDecoration(
                            color:Theme.of(context).colorScheme.surface,
                            border:Border.all(color:Theme.of(context).colorScheme.outlineVariant),
                            boxShadow:const [BoxShadow(color:Color(0x22000000),blurRadius:16,offset:Offset(0,4))],
                          ),""")
    s=once(s,"                              padding: const EdgeInsets.all(24),","                              padding: const EdgeInsets.symmetric(horizontal:36,vertical:42),")
    f.write_text(s,encoding='utf-8')
    (root/'lib/court_data.dart').write_text(API,encoding='utf-8')
    (root/'lib/ocr_review.dart').write_text(OCR,encoding='utf-8')
    (root/'test/court_data_test.dart').write_text(TEST,encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    apply(p.parse_args().source)
