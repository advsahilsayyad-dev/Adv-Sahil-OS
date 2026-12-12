"""Native court portfolio, calendar and explicit in-app official services.
All counts derive from stored records, never from an assumed court response."""
from pathlib import Path
import argparse

DART=r"""import 'package:flutter/material.dart';
import 'court_companion.dart';
import 'history_pdf.dart';

typedef PortfolioRow=Map<String,Object?>;
String _text(PortfolioRow row,String key)=>row[key]?.toString()??'';
String portfolioDay(DateTime d)=>d.toIso8601String().split('T').first;
String portfolioGroup(PortfolioRow row){
  if(_text(row,'status')=='Disposed')return 'Disposed';
  if(_text(row,'status')=='Archived')return 'Archived';
  final date=historyDate(_text(row,'next_date'));
  if(date==null||date.isEmpty)return 'Undated';
  return date;
}
Map<String,int> portfolioCounts(Iterable<PortfolioRow> rows){
  final counts=<String,int>{};
  for(final r in rows){
    final group=portfolioGroup(r);
    if(historyDate(group)?.isNotEmpty==true)counts.update(group,(n)=>n+1,ifAbsent:()=>1);
  }
  return counts;
}
Map<String,List<PortfolioRow>> portfolioGroups(Iterable<PortfolioRow> rows,{required bool dateWise}){
  final groups=<String,List<PortfolioRow>>{};
  for(final row in rows){
    final group=dateWise?portfolioGroup(row):(_text(row,'court').trim().isEmpty?'Court not recorded':_text(row,'court'));
    groups.putIfAbsent(group,()=>[]).add(row);
  }
  final keys=groups.keys.toList()..sort();
  if(dateWise){
    for(final key in ['Archived','Undated','Disposed']){
      if(keys.remove(key))keys.insert(0,key);
    }
  }
  return {for(final k in keys)k:groups[k]!};
}
class CourtPortfolio extends StatefulWidget{
  const CourtPortfolio({super.key,required this.rows,required this.onOpen,required this.calendar});
  final List<PortfolioRow> rows;
  final ValueChanged<PortfolioRow> onOpen;
  final bool calendar;
  @override State<CourtPortfolio> createState()=>_PortfolioState();
}
class _PortfolioState extends State<CourtPortfolio>{
  DateTime month=DateTime(DateTime.now().year,DateTime.now().month);
  DateTime selected=DateTime.now();
  bool dateWise=true;
  String query='';
  Widget caseTile(PortfolioRow r)=>ListTile(
    title:Text(_text(r,'title').isEmpty?_text(r,'number'):_text(r,'title')),
    subtitle:Text([_text(r,'number'),_text(r,'court'),officeCnr(r),
      if(_text(r,'next_date').isNotEmpty)printedDate(_text(r,'next_date'))].where((s)=>s.isNotEmpty).join(' · ')),
    trailing:const Icon(Icons.chevron_right),onTap:()=>widget.onOpen(r));
  List<Widget> groups(List<PortfolioRow> rows,{required bool byDate}){
    final items=portfolioGroups(rows,dateWise:byDate);
    return [for(final e in items.entries)Card(child:ExpansionTile(
      key:PageStorageKey('portfolio-'+e.key),
      title:Text((byDate&&historyDate(e.key)?.isNotEmpty==true?printedDate(e.key):e.key)+' ('+e.value.length.toString()+')'),
      children:byDate?[for(final c in portfolioGroups(e.value,dateWise:false).entries)ExpansionTile(
        key:PageStorageKey(e.key+'-'+c.key),title:Text(c.key+' ('+c.value.length.toString()+')'),
        children:c.value.map(caseTile).toList())]:e.value.map(caseTile).toList()))];
  }
  @override Widget build(BuildContext context){
    final all=widget.rows;
    final rows=all.where((r)=>r.values.join(' ').toLowerCase().contains(query.trim().toLowerCase())).toList();
    final counts=portfolioCounts(all);
    final scheme=Theme.of(context).colorScheme;
    final first=month.subtract(Duration(days:month.weekday%7));
    final days=DateTime(month.year,month.month+1,0).day;
    final cells=((month.weekday%7+days+6)~/7)*7;
    final chosen=rows.where((r)=>portfolioGroup(r)==portfolioDay(selected)).toList();
    return Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
      Text(widget.calendar?'Hearing calendar':'Registered court matters',style:Theme.of(context).textTheme.titleLarge),
      const Text('Counts reflect your saved office records, not a live official cause list.'),
      if(widget.calendar)...[
        Row(children:[
          IconButton(onPressed:()=>setState(()=>month=DateTime(month.year,month.month-1)),icon:const Icon(Icons.chevron_left),tooltip:'Previous month'),
          Expanded(child:Text(MaterialLocalizations.of(context).formatMonthYear(month),textAlign:TextAlign.center,style:Theme.of(context).textTheme.titleMedium)),
          IconButton(onPressed:()=>setState(()=>month=DateTime(month.year,month.month+1)),icon:const Icon(Icons.chevron_right),tooltip:'Next month'),
        ]),
        Row(children:[for(final d in ['S','M','T','W','T','F','S'])Expanded(child:Center(child:Text(d)))]),
        const SizedBox(height:6),
        GridView.builder(shrinkWrap:true,physics:const NeverScrollableScrollPhysics(),itemCount:cells,
          gridDelegate:const SliverGridDelegateWithFixedCrossAxisCount(crossAxisCount:7,crossAxisSpacing:3,mainAxisSpacing:3,childAspectRatio:.92),
          itemBuilder:(context,i){
            final d=DateTime(first.year,first.month,first.day+i),key=portfolioDay(d);
            final count=counts[key]??0,chosenDay=key==portfolioDay(selected),outside=d.month!=month.month;
            return Semantics(button:true,selected:chosenDay,label:printedDate(key)+', '+count.toString()+' saved hearings',
              child:Material(color:chosenDay?scheme.primaryContainer:scheme.surfaceContainerHighest,
                borderRadius:BorderRadius.circular(9),child:InkWell(borderRadius:BorderRadius.circular(9),
                  onTap:()=>setState(()=>selected=d),child:Column(mainAxisAlignment:MainAxisAlignment.center,children:[
                    Text(d.day.toString(),style:TextStyle(fontSize:12,color:outside?scheme.onSurfaceVariant.withValues(alpha:.55):scheme.onSurface)),
                    if(count>0)Text(count.toString(),style:TextStyle(fontSize:11,fontWeight:FontWeight.bold,color:scheme.primary)),
                  ]))));
          }),
        TextButton(onPressed:()=>setState((){selected=DateTime.now();month=DateTime(selected.year,selected.month);}),child:const Text('Today')),
        Text(printedDate(portfolioDay(selected))+' · '+chosen.length.toString()+' hearings',style:Theme.of(context).textTheme.titleMedium),
        if(chosen.isEmpty)const Padding(padding:EdgeInsets.all(12),child:Text('No saved hearings on this date.')),
        ...groups(chosen,byDate:false),
      ]else...[
        Wrap(spacing:8,runSpacing:6,children:[
          Chip(label:Text('All '+all.length.toString())),
          Chip(label:Text('Disposed '+all.where((r)=>portfolioGroup(r)=='Disposed').length.toString())),
          Chip(label:Text('Undated '+all.where((r)=>portfolioGroup(r)=='Undated').length.toString())),
        ]),
        TextField(onChanged:(v)=>setState(()=>query=v),decoration:const InputDecoration(prefixIcon:Icon(Icons.search),labelText:'Search saved case records')),
        Wrap(spacing:8,children:[
          ChoiceChip(label:const Text('Date wise'),selected:dateWise,onSelected:(_)=>setState(()=>dateWise=true)),
          ChoiceChip(label:const Text('Court wise'),selected:!dateWise,onSelected:(_)=>setState(()=>dateWise=false)),
        ]),
        if(rows.isEmpty)const Padding(padding:EdgeInsets.all(12),child:Text('No matching registered cases.')),
        ...groups(rows,byDate:dateWise),
      ],
    ]);
  }
}
"""

BUILD=r"""  @override Widget build(BuildContext context){
    final q=filter.text.trim().toLowerCase();
    final visible=saved.where((r)=>(r.cnr+' '+r.title).toLowerCase().contains(q)).toList();
    final byId={for(final m in officeMatters)m['id'].toString():m};
    final linkedIds=saved.map((r)=>r.matterId).whereType<String>().toSet();
    final registered=officeMatters.where((m)=>linkedIds.contains(m['id']?.toString())||officeCnr(m).isNotEmpty).toList();
    const modes={'cnr':'CNR number','case':'Case number','filing':'Filing number','party':'Party name',
      'advocate':'Advocate / bar registration / date case list','fir':'FIR number','act':'Act','type':'Case type',
      'caveat':'Caveat','pretrial':'Pre-trial application'};
    final officialHome=high?highCourtUrl:districtCnrUrl;
    final officialStatus=high?highCourtUrl:districtStatusUrl;
    return Scaffold(appBar:AppBar(title:const Text('Court services'),actions:[
      IconButton(onPressed:busy?null:export,icon:const Icon(Icons.file_download_outlined),tooltip:'Export saved CNR list')]),
      bottomNavigationBar:NavigationBar(selectedIndex:section,onDestinationSelected:busy?null:(v)=>setState(()=>section=v),destinations:const [
        NavigationDestination(icon:Icon(Icons.home_outlined),label:'Home'),
        NavigationDestination(icon:Icon(Icons.manage_search),label:'Case status'),
        NavigationDestination(icon:Icon(Icons.event_note_outlined),label:'Cause list'),
        NavigationDestination(icon:Icon(Icons.folder_open_outlined),label:'My cases'),
      ]),
      body:WorkspaceBackground(child:SafeArea(top:false,child:ListView(padding:const EdgeInsets.all(16),children:[
        if(section!=3)Wrap(spacing:8,children:[
          ChoiceChip(label:const Text('District court'),selected:!high,onSelected:busy?null:(_)=>setState(()=>high=false)),
          ChoiceChip(label:const Text('High court'),selected:high,onSelected:busy?null:(_)=>setState(()=>high=true)),
        ]),
        if(section==0)...[
          Text('Court services',style:Theme.of(context).textTheme.headlineSmall),
          const Text('Free official court portal inside this app. The court service may require CAPTCHA. No external eCourts app launch.'),
          const SizedBox(height:12),
          TextField(controller:input,enabled:!busy,textCapitalization:TextCapitalization.characters,decoration:const InputDecoration(labelText:'16-character CNR',prefixIcon:Icon(Icons.search))),
          Wrap(spacing:8,runSpacing:8,children:[
            FilledButton.icon(onPressed:busy?null:(){
              final c=normalizeCnr(input.text);if(c==null){message('Enter a valid CNR.');return;}search(officialHome,c);
            },icon:const Icon(Icons.search),label:const Text('Official CNR search')),
            OutlinedButton.icon(onPressed:busy?null:()=>add(input.text),icon:const Icon(Icons.bookmark_add_outlined),label:const Text('Save CNR')),
          ]),
          const SizedBox(height:12),
          GlassPanel(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
            Text(saved.length.toString()+' saved CNRs',style:Theme.of(context).textTheme.titleLarge),
            Text(registered.length.toString()+' registered office cases'),
            FilledButton.tonal(onPressed:busy?null:()=>setState(()=>section=3),child:const Text('Open My cases')),
            OutlinedButton(onPressed:busy?null:importFile,child:const Text('Import official myCases.txt')),
          ])),
          const SizedBox(height:12),
          ExpansionTile(title:const Text('Optional third-party service'),children:[
            TextButton(onPressed:busy?null:()=>providerPage(normalizeCnr(input.text)),child:const Text('Optional paid API (not required)')),
          ]),
        ],
        if(section==1)...[
          Text('Case status',style:Theme.of(context).textTheme.titleLarge),
          const Text('Choose the search method in the official in-app portal. Native live results require a supported court data interface.'),
          GlassChoiceField<String>(label:'Search method',options:modes,value:mode,onChanged:busy?null:(v)=>setState(()=>mode=v)),
          if(mode=='cnr')TextField(controller:input,enabled:!busy,decoration:const InputDecoration(labelText:'CNR number')),
          FilledButton.icon(onPressed:busy?null:(){
            if(mode=='cnr'){final c=normalizeCnr(input.text);if(c==null){message('Enter a valid CNR.');return;}search(officialHome,c);}
            else{search(officialStatus);}
          },icon:const Icon(Icons.search),label:const Text('Open official search inside app')),
          Text('Selected method: '+modes[mode]!+'. Available methods and verification are controlled by the selected court portal.'),
        ],
        if(section==2)...[
          Text('Cause lists',style:Theme.of(context).textTheme.titleLarge),
          const Text('The official portal supplies the State, District, Court Complex, Court, date and Civil / Criminal selections. Use its Cause List menu. This is not an automatically retrieved native cause list.'),
          FilledButton.icon(onPressed:busy?null:()=>search(officialHome),icon:const Icon(Icons.account_balance_outlined),label:const Text('Official cause list portal (in app)')),
          const SizedBox(height:16),
          CourtPortfolio(key:const ValueKey('cause-local'),rows:registered,onOpen:widget.openMatter,calendar:true),
        ],
        if(section==3)...[
          Wrap(spacing:8,runSpacing:8,children:[
            ChoiceChip(label:const Text('Calendar'),selected:calendar,onSelected:(_)=>setState(()=>calendar=true)),
            ChoiceChip(label:const Text('My cases'),selected:!calendar,onSelected:(_)=>setState(()=>calendar=false)),
            OutlinedButton.icon(onPressed:busy?null:importFile,icon:const Icon(Icons.file_upload_outlined),label:const Text('Import myCases.txt')),
            TextButton(onPressed:busy?null:paste,child:const Text('Paste CNRs')),
          ]),
          CourtPortfolio(key:ValueKey(calendar?'calendar':'cases'),rows:registered,onOpen:widget.openMatter,calendar:calendar),
          if(!calendar)...[
            const Divider(),
            Text('Saved CNRs · '+saved.length.toString(),style:Theme.of(context).textTheme.titleLarge),
            const Text('Unregistered CNRs have no verified hearing date. Import does not automatically retrieve court records.'),
            TextField(controller:filter,onChanged:(_)=>setState((){}),decoration:const InputDecoration(labelText:'Search CNRs / labels')),
            if(visible.isEmpty)const Text('No matching CNRs.'),
            for(final r in visible)Card(child:ExpansionTile(
              title:Text(r.title.isEmpty?r.cnr:r.title),subtitle:Text(r.cnr),
              children:[
                Text(byId.containsKey(r.matterId)?'Linked: '+byId[r.matterId]!['number'].toString():'Not linked to an office matter'),
                Wrap(spacing:4,children:[
                  TextButton.icon(onPressed:busy?null:()=>search(officialHome,r.cnr),icon:const Icon(Icons.refresh),label:const Text('Official court record')),
                  if(!byId.containsKey(r.matterId))FilledButton.tonalIcon(onPressed:busy?null:()=>registerMatter(r),icon:const Icon(Icons.add_link),label:const Text('Register office matter')),
                  TextButton(onPressed:busy?null:()=>link(r),child:const Text('Link matter')),
                  if(byId.containsKey(r.matterId))TextButton(onPressed:busy?null:()=>widget.openMatter(byId[r.matterId]!),child:const Text('Open matter')),
                  IconButton(onPressed:busy?null:()=>edit(r),icon:const Icon(Icons.edit_outlined),tooltip:'Edit label'),
                  IconButton(onPressed:busy?null:()=>remove(r),icon:const Icon(Icons.delete_outline),tooltip:'Remove saved CNR'),
                  TextButton(onPressed:busy?null:()=>providerPage(r.cnr),child:const Text('Optional API history')),
                ]),
              ],
            )),
          ],
        ],
      ]))));
  }
"""

TEST=r"""import 'package:flutter_test/flutter_test.dart';
import 'package:adv_sahil_os/court_portfolio.dart';
void main(){
  test('calendar counts real dated active cases and excludes disposed and undated',(){
    final rows=<PortfolioRow>[
      {'id':'1','status':'Pending','next_date':'2026-12-14','court':'Civil Court'},
      {'id':'2','status':'Pending','next_date':'2026-12-14','court':'Sessions Court'},
      {'id':'3','status':'Disposed','next_date':'2026-12-14'},
      {'id':'4','status':'Pending','next_date':null},
      {'id':'5','status':'Archived','next_date':'2026-12-14'},
    ];
    expect(portfolioCounts(rows),{'2026-12-14':2});
    final grouped=portfolioGroups(rows,dateWise:true);
    expect(grouped['Disposed']!.length,1);
    expect(grouped['Undated']!.length,1);
    expect(portfolioGroups(grouped['2026-12-14']!,dateWise:false).keys,['Civil Court','Sessions Court']);
  });
}
"""

def once(s,a,b):
    if s.count(a)!=1:raise SystemExit('Unexpected portfolio anchor: '+a[:100])
    return s.replace(a,b,1)

def apply(root):
    f=root/'lib/court_finder.dart'
    s=f.read_text(encoding='utf-8')
    s=once(s,"import 'package:android_intent_plus/android_intent.dart';\n","")
    s=once(s,"import 'court_companion.dart';","import 'court_companion.dart';\nimport 'court_portfolio.dart';")
    s=once(s,"  String mode='cnr';","  String mode='cnr';\n  int section=0;\n  bool high=false,calendar=false;")
    start=s.index('  Future<void> openOfficialApp(')
    end=s.index('  Future<void> importFile()',start)
    s=s[:start]+s[end:]
    start=s.index('  @override Widget build(BuildContext context){',s.index('class _CourtFinderState'))
    s=s[:start]+BUILD+'}\n'
    f.write_text(s,encoding='utf-8')
    (root/'lib/court_portfolio.dart').write_text(DART,encoding='utf-8')
    (root/'test/court_portfolio_test.dart').write_text(TEST,encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    apply(p.parse_args().source)
