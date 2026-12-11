"""Consolidated workspace redesign on the existing local-first Flutter backend."""
from pathlib import Path
import argparse

DART=r"""import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'ui.dart';
import 'glass_choice.dart';
import 'interim_relief.dart';
import 'revenue_record.dart';

typedef MatterRow = Map<String,Object?>;
String field(MatterRow row,String key)=>row[key]?.toString()??'';
String localDay(DateTime date)=>date.toIso8601String().split('T').first;
List<MatterRow> orderedMatters(Iterable<MatterRow> rows)=>rows.toList()..sort((a,b){
  final x=field(a,'next_date'),y=field(b,'next_date');
  final compare=(x.isEmpty?'9999':x).compareTo(y.isEmpty?'9999':y);
  return compare==0?field(a,'court').compareTo(field(b,'court')):compare;
});
List<MatterRow> pastMatters(Iterable<MatterRow> rows,DateTime now)=>orderedMatters(rows.where((r){
  final d=field(r,'next_date');
  return r['status']=='Pending'&&d.isNotEmpty&&d.compareTo(localDay(now))<0;
}));
String lifecycle(MatterRow row)=>RevenueRecord.decode(field(row,'notes'),field(row,'status')).lifecycle;

class DeskAction{
  const DeskAction(this.title,this.description,this.icon,this.run);
  final String title,description;
  final IconData icon;
  final VoidCallback? run;
}

class DeskSection extends StatelessWidget{
  const DeskSection(this.title,{super.key,this.subtitle='',this.trailing});
  final String title,subtitle;
  final Widget? trailing;
  @override Widget build(BuildContext context)=>Padding(
    padding:const EdgeInsets.only(top:20,bottom:10),
    child:Row(children:[
      Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text(title,style:Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight:FontWeight.w700,letterSpacing:-.5)),
        if(subtitle.isNotEmpty)Text(subtitle,style:Theme.of(context).textTheme.bodySmall),
      ])),
      if(trailing!=null)trailing!,
    ]));
}
class DeskEmpty extends StatelessWidget{
  const DeskEmpty(this.title,this.description,{super.key,this.action});
  final String title,description;
  final Widget? action;
  @override Widget build(BuildContext context)=>GlassPanel(child:Column(
    crossAxisAlignment:CrossAxisAlignment.start,children:[
      Icon(Icons.inbox_outlined,size:32,color:Theme.of(context).colorScheme.primary),
      const SizedBox(height:10),Text(title,style:Theme.of(context).textTheme.titleMedium),
      const SizedBox(height:4),Text(description),
      if(action!=null)...[const SizedBox(height:10),action!],
    ]));
}
class DeskHero extends StatelessWidget{
  const DeskHero({super.key,required this.eyebrow,required this.title,required this.subtitle,required this.child});
  final String eyebrow,title,subtitle;
  final Widget child;
  @override Widget build(BuildContext context)=>Container(
    decoration:BoxDecoration(borderRadius:BorderRadius.circular(30),
      gradient:const LinearGradient(begin:Alignment.topLeft,end:Alignment.bottomRight,
        colors:[Color(0xff122938),Color(0xff295052),Color(0xff1b3041)]),
      border:Border.all(color:const Color(0x55cbe2df)),
      boxShadow:const [BoxShadow(color:Color(0x24122635),blurRadius:24,offset:Offset(0,10))]),
    child:ClipRRect(borderRadius:BorderRadius.circular(30),child:Stack(children:[
      Positioned(right:-60,top:-90,child:IgnorePointer(child:Container(width:260,height:260,
        decoration:BoxDecoration(shape:BoxShape.circle,border:Border.all(color:const Color(0x24ffffff),width:30))))),
      Padding(padding:const EdgeInsets.all(22),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text(eyebrow,style:const TextStyle(color:Color(0xffd2e6de),fontSize:11,fontWeight:FontWeight.w700,letterSpacing:1.6)),
        const SizedBox(height:10),
        Text(title,style:const TextStyle(color:Colors.white,fontSize:28,height:1.15,fontWeight:FontWeight.w700,letterSpacing:-.6)),
        const SizedBox(height:7),Text(subtitle,style:const TextStyle(color:Color(0xffd1e2e2),fontSize:13)),
        const SizedBox(height:16),child,
      ])),
    ])));
}
class DeskMetric extends StatelessWidget{
  const DeskMetric(this.label,this.value,{super.key,this.onTap});
  final String label,value;
  final VoidCallback? onTap;
  @override Widget build(BuildContext context)=>Material(color:Colors.transparent,child:InkWell(
    onTap:onTap,borderRadius:BorderRadius.circular(18),child:Container(
      padding:const EdgeInsets.all(12),decoration:BoxDecoration(color:const Color(0x16ffffff),
        border:Border.all(color:const Color(0x28ffffff)),borderRadius:BorderRadius.circular(18)),
      child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text(value,style:const TextStyle(color:Colors.white,fontSize:21,fontWeight:FontWeight.w700),maxLines:2,overflow:TextOverflow.ellipsis),
        const SizedBox(height:3),Text(label,style:const TextStyle(color:Color(0xffdcebea),fontSize:12)),
      ]))));
}
class DeskDock extends StatelessWidget{
  const DeskDock({super.key,required this.selected,required this.wide,required this.onSelect,required this.onCommands});
  final int selected;
  final bool wide;
  final ValueChanged<int> onSelect;
  final VoidCallback onCommands;
  @override Widget build(BuildContext context){
    const labels=['Home','Cases','Diary','Workspace'];
    const icons=[Icons.space_dashboard_outlined,Icons.work_outline,Icons.calendar_month_outlined,Icons.grid_view_rounded];
    final scheme=Theme.of(context).colorScheme;
    Widget item(int i)=>Semantics(button:true,selected:i==selected,child:Material(
      color:Colors.transparent,child:InkWell(borderRadius:BorderRadius.circular(20),
        onTap:(){HapticFeedback.selectionClick();if(i==3){onCommands();}else{onSelect(i);}},
        child:AnimatedContainer(duration:const Duration(milliseconds:210),curve:Curves.easeOutCubic,
          padding:EdgeInsets.symmetric(vertical:12,horizontal:wide?12:3),
          decoration:BoxDecoration(borderRadius:BorderRadius.circular(20),
            color:i==selected?scheme.primaryContainer:Colors.transparent),
          child:wide?Row(children:[Icon(icons[i]),const SizedBox(width:10),Expanded(child:Text(tr(labels[i]),style:const TextStyle(fontWeight:FontWeight.w600)))])
            :Column(mainAxisSize:MainAxisSize.min,children:[
              Icon(icons[i],size:23),const SizedBox(height:4),Text(tr(labels[i]),maxLines:1,overflow:TextOverflow.ellipsis,style:const TextStyle(fontSize:10,fontWeight:FontWeight.w600)),
            ])))));
    return Padding(padding:EdgeInsets.fromLTRB(12,wide?16:4,12,8),child:GlassPanel(
      padding:const EdgeInsets.all(6),child:wide?Column(mainAxisSize:MainAxisSize.min,children:[
        const Padding(padding:EdgeInsets.all(12),child:Text('PRIVATE CHAMBER',style:TextStyle(fontSize:11,letterSpacing:1.2,fontWeight:FontWeight.w700))),
        for(var i=0;i<4;i++)item(i),
      ]):Row(children:[for(var i=0;i<4;i++)Expanded(child:item(i))])));
  }
}

Future<void> openCommands(BuildContext context,List<DeskAction> actions,List<MatterRow> rows,ValueChanged<MatterRow>? onCase)async{
  final selected=await showDialog<DeskAction>(context:context,builder:(_)=>_CommandPanel(actions:actions,rows:rows,onCase:onCase));
  if(selected!=null&&context.mounted){HapticFeedback.selectionClick();selected.run?.call();}
}
class _CommandPanel extends StatefulWidget{
  const _CommandPanel({required this.actions,required this.rows,required this.onCase});
  final List<DeskAction> actions;
  final List<MatterRow> rows;
  final ValueChanged<MatterRow>? onCase;
  @override State<_CommandPanel> createState()=>_CommandState();
}
class _CommandState extends State<_CommandPanel>{
  String query='';
  @override Widget build(BuildContext context){
    final q=query.trim().toLowerCase();
    final actions=widget.actions.where((a)=>(a.title+' '+a.description).toLowerCase().contains(q));
    final cases=q.isEmpty?<MatterRow>[]:widget.rows.where((r)=>r.values.join(' ').toLowerCase().contains(q)).take(20).toList();
    return Dialog(backgroundColor:Colors.transparent,child:ConstrainedBox(
      constraints:BoxConstraints(maxWidth:600,maxHeight:MediaQuery.sizeOf(context).height*.78),
      child:GlassPanel(padding:const EdgeInsets.all(16),child:Column(mainAxisSize:MainAxisSize.min,children:[
        Row(children:[Expanded(child:Text('Command centre',style:Theme.of(context).textTheme.titleLarge)),
          IconButton(onPressed:()=>Navigator.pop(context),icon:const Icon(Icons.close),tooltip:'Close')]),
        TextField(autofocus:true,onChanged:(v)=>setState(()=>query=v),
          decoration:const InputDecoration(prefixIcon:Icon(Icons.search),hintText:'Find a case or workspace action')),
        const SizedBox(height:10),
        Flexible(child:ListView(shrinkWrap:true,children:[
          if(cases.isNotEmpty)const Padding(padding:EdgeInsets.all(8),child:Text('CASES')),
          for(final row in cases)ListTile(leading:const Icon(Icons.work_outline),title:Text(field(row,'number')),
            subtitle:Text(field(row,'title'),maxLines:2,overflow:TextOverflow.ellipsis),
            enabled:widget.onCase!=null,onTap:widget.onCase==null?null:()=>Navigator.pop(context,
              DeskAction('Case','',Icons.work_outline,()=>widget.onCase!(row)))),
          if(actions.isNotEmpty)const Padding(padding:EdgeInsets.all(8),child:Text('WORKSPACE ACTIONS')),
          for(final a in actions)ListTile(leading:Icon(a.icon),title:Text(a.title),subtitle:Text(a.description),
            enabled:a.run!=null,onTap:a.run==null?null:()=>Navigator.pop(context,a),trailing:const Icon(Icons.chevron_right)),
          if(actions.isEmpty&&cases.isEmpty)const Padding(padding:EdgeInsets.all(16),child:Text('No matching case or action.')),
        ])),
      ])),
    ));
  }
}
class DeskCase extends StatelessWidget{
  const DeskCase({super.key,required this.row,required this.dateLabel,this.onOpen,this.onEdit,this.onHearing});
  final MatterRow row;
  final String dateLabel;
  final VoidCallback? onOpen,onEdit,onHearing;
  @override Widget build(BuildContext context){
    final theme=Theme.of(context),scheme=theme.colorScheme;
    final d=DateTime.tryParse(field(row,'next_date'));
    return Padding(padding:const EdgeInsets.only(bottom:8),child:Material(
      color:scheme.surface.withValues(alpha:.94),
      shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(20),side:BorderSide(color:scheme.outlineVariant.withValues(alpha:.45))),
      clipBehavior:Clip.antiAlias,child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        InkWell(onTap:onOpen,child:Padding(padding:const EdgeInsets.all(14),child:Row(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Container(width:49,height:62,decoration:BoxDecoration(color:scheme.primaryContainer,borderRadius:BorderRadius.circular(15)),
            child:Column(mainAxisAlignment:MainAxisAlignment.center,children:[
              Text(d==null?'—':d.day.toString(),style:TextStyle(fontSize:21,fontWeight:FontWeight.w700,color:scheme.onPrimaryContainer)),
              Text(d==null?'TBA':const ['JAN','FEB','MAR','APR','MAY','JUN','JUL','AUG','SEP','OCT','NOV','DEC'][d.month-1],
                style:TextStyle(fontSize:10,color:scheme.onPrimaryContainer)),
            ])),
          const SizedBox(width:12),Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
            Text(field(row,'number'),style:theme.textTheme.labelLarge?.copyWith(color:scheme.primary,fontWeight:FontWeight.w700)),
            Text(field(row,'title'),maxLines:2,overflow:TextOverflow.ellipsis,style:theme.textTheme.titleMedium?.copyWith(fontWeight:FontWeight.w700)),
            const SizedBox(height:4),Text(field(row,'court')+' · '+field(row,'stage'),maxLines:2,overflow:TextOverflow.ellipsis,style:theme.textTheme.bodySmall),
            Text(dateLabel+' · '+lifecycle(row),style:theme.textTheme.bodySmall),
          ])),const Icon(Icons.chevron_right),
        ]))),
        if(onEdit!=null||onHearing!=null)Padding(padding:const EdgeInsets.fromLTRB(10,0,10,6),child:Wrap(alignment:WrapAlignment.end,children:[
          if(onEdit!=null)TextButton.icon(onPressed:onEdit,icon:const Icon(Icons.edit_outlined,size:17),label:const Text('Edit')),
          if(row['status']=='Pending'&&onHearing!=null)TextButton.icon(onPressed:onHearing,icon:const Icon(Icons.event_note_outlined,size:17),label:const Text('Record hearing')),
        ])),
        ReliefAlerts(row:row),
      ])));
  }
}

class ChamberDesk extends StatelessWidget{
  const ChamberDesk({super.key,required this.tab,required this.wide,required this.blocked,required this.brand,
    required this.syncStatus,required this.conflictCount,required this.rows,required this.items,required this.active,
    required this.query,required this.filter,required this.courtFilter,required this.diaryCourt,required this.date,required this.diaryDays,
    required this.actions,required this.onTab,required this.onQuery,required this.onFilter,required this.onCourt,
    required this.onDiaryCourt,required this.onDate,required this.onPeriod,required this.onNew,required this.onOpen,
    required this.onEdit,required this.onHearing,required this.onBulk,required this.onAlerts,required this.onConflicts,required this.dateLabel});
  final int tab,diaryDays,conflictCount;
  final bool wide,blocked;
  final String brand,syncStatus,query,filter,courtFilter,diaryCourt;
  final List<MatterRow> rows,items,active;
  final DateTime date;
  final List<DeskAction> actions;
  final ValueChanged<int> onTab,onPeriod;
  final ValueChanged<String> onQuery,onFilter,onCourt,onDiaryCourt;
  final ValueChanged<DateTime> onDate;
  final VoidCallback onNew,onBulk,onAlerts,onConflicts;
  final ValueChanged<MatterRow> onOpen,onEdit,onHearing;
  final String Function(Object?) dateLabel;
  @override Widget build(BuildContext context){
    final now=DateTime.now(),tomorrow=DateTime(now.year,now.month,now.day+1);
    final overdue=pastMatters(active,now);
    final scheme=Theme.of(context).colorScheme;
    final courts={'All':tr('All'),for(final r in rows)field(r,'court'):field(r,'court')};
    void commands()=>openCommands(context,actions,rows,blocked?null:onOpen);
    void today(){onDate(now);onPeriod(1);onTab(2);}
    final content=CustomScrollView(key:PageStorageKey('desk-'+tab.toString()),slivers:[
      SliverPadding(padding:EdgeInsets.fromLTRB(wide?24:16,12,wide?24:16,0),sliver:SliverToBoxAdapter(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Row(children:[Icon(Icons.cloud_outlined,size:17,color:scheme.primary),const SizedBox(width:7),
          Expanded(child:Text(syncStatus,maxLines:2,overflow:TextOverflow.ellipsis,style:Theme.of(context).textTheme.bodySmall)),
          if(conflictCount>0)TextButton(onPressed:blocked?null:onConflicts,child:Text('$conflictCount conflicts')),
          IconButton(onPressed:commands,icon:const Icon(Icons.search),tooltip:'Command centre'),
        ]),
        if(tab==0)...[
          DeskHero(eyebrow:'PRIVATE LITIGATION WORKSPACE',title:brand,subtitle:MaterialLocalizations.of(context).formatFullDate(now),
            child:LayoutBuilder(builder:(context,b){
              final cols=b.maxWidth>=680?4:2;
              final width=(b.maxWidth-(cols-1)*10)/cols;
              return Wrap(spacing:10,runSpacing:10,children:[
                SizedBox(width:width,child:DeskMetric('Today’s hearings',items.length.toString(),onTap:today)),
                SizedBox(width:width,child:DeskMetric('Active matters',active.length.toString(),onTap:(){onFilter('Pending');onTab(1);})),
                SizedBox(width:width,child:DeskMetric('Tomorrow',active.where((r)=>r['next_date']==localDay(tomorrow)).length.toString(),onTap:(){onDate(tomorrow);onPeriod(1);onTab(2);})),
                SizedBox(width:width,child:DeskMetric('Date awaited',active.where((r)=>field(r,'next_date').isEmpty).length.toString(),onTap:blocked?null:onAlerts)),
              ]);
            })),
          const SizedBox(height:12),
          Wrap(spacing:8,runSpacing:8,children:[
            FilledButton.icon(onPressed:blocked?null:onNew,icon:const Icon(Icons.add),label:Text(tr('New case'))),
            OutlinedButton.icon(onPressed:blocked?null:onBulk,icon:const Icon(Icons.event_repeat),label:const Text('Bulk adjourn')),
            OutlinedButton.icon(onPressed:commands,icon:const Icon(Icons.search),label:const Text('Find anything')),
          ]),
          if(overdue.isNotEmpty)...[
            const DeskSection('Needs attention',subtitle:'Saved dates that have passed'),
            for(final r in overdue.take(2))DeskCase(row:r,dateLabel:dateLabel(r['next_date']),onOpen:blocked?null:()=>onOpen(r),onHearing:blocked?null:()=>onHearing(r)),
            if(overdue.length>2)TextButton(onPressed:blocked?null:onAlerts,child:Text('Review all '+overdue.length.toString()+' past dates')),
          ],
          const SizedBox(height:12),ReliefOverview(rows:rows,onOpen:blocked?null:onOpen),
          DeskSection('Today’s court board',subtitle:items.length.toString()+' scheduled matters',trailing:TextButton(onPressed:today,child:const Text('Diary'))),
        ],
        if(tab==1)...[
          DeskSection('Case library',subtitle:'Find any matter by case number, party or property',
            trailing:IconButton(onPressed:blocked?null:onNew,icon:const Icon(Icons.add_circle_outline),tooltip:'New case')),
          TextFormField(initialValue:query,onChanged:onQuery,decoration:const InputDecoration(prefixIcon:Icon(Icons.search),hintText:'Case no., party, village, Gat or keyword')),
          const SizedBox(height:10),Wrap(spacing:7,runSpacing:5,children:[
            for(final f in ['All','Pending','Disposed','Archived'])ChoiceChip(label:Text(tr(f)),selected:filter==f,onSelected:(_)=>onFilter(f)),
          ]),
          const SizedBox(height:10),GlassChoiceField<String>(label:tr('Court / authority'),options:courts,value:courtFilter,onChanged:onCourt),
          DeskSection(items.length.toString()+' matters',subtitle:'Open a case to continue working'),
        ],
        if(tab==2)...[
          const DeskSection('Court mode',subtitle:'Hearing schedule and direct Roznama updates'),
          GlassPanel(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
            Row(children:[
              IconButton(onPressed:()=>onDate(DateTime(date.year,date.month,date.day-diaryDays)),icon:const Icon(Icons.chevron_left),tooltip:'Previous period'),
              Expanded(child:TextButton(key:const ValueKey('court-diary-date-picker'),onPressed:()async{
                final d=await showDatePicker(context:context,initialDate:date,firstDate:DateTime(1900),lastDate:DateTime(2200,12,31));
                if(d!=null&&context.mounted)onDate(d);
              },child:Text(dateLabel(localDay(date)),style:Theme.of(context).textTheme.titleMedium))),
              IconButton(onPressed:()=>onDate(DateTime(date.year,date.month,date.day+diaryDays)),icon:const Icon(Icons.chevron_right),tooltip:'Next period'),
            ]),
            Wrap(spacing:6,runSpacing:5,children:[
              for(final n in [1,7,30])ChoiceChip(label:Text(n==1?'Day':'$n days'),selected:diaryDays==n,onSelected:(_)=>onPeriod(n)),
              TextButton(onPressed:today,child:const Text('Today')),
              TextButton(onPressed:(){onDate(tomorrow);onPeriod(1);},child:const Text('Tomorrow')),
            ]),
            const SizedBox(height:8),GlassChoiceField<String>(label:tr('Court / authority'),options:courts,value:diaryCourt,onChanged:onDiaryCourt),
          ])),
          const SizedBox(height:10),FilledButton.icon(onPressed:blocked?null:onBulk,icon:const Icon(Icons.event_repeat),label:const Text('Bulk adjourn selected')),
          DeskSection(items.length.toString()+' scheduled matters',subtitle:'Record hearings without leaving the diary first'),
        ],
      ]))),
      if(items.isEmpty)SliverPadding(padding:const EdgeInsets.symmetric(horizontal:16),sliver:SliverToBoxAdapter(child:DeskEmpty(
        tab==1?'No matching matters':'No scheduled hearings',tab==1?'Change filters or create a new case.':'Saved diary entries will appear here.',
        action:tab==1?TextButton(onPressed:blocked?null:onNew,child:Text(tr('New case'))):null))),
      SliverPadding(padding:EdgeInsets.symmetric(horizontal:wide?24:16),sliver:SliverList.builder(
        itemCount:items.length,itemBuilder:(context,i){
          final r=items[i];
          return DeskCase(key:ValueKey(r['id']),row:r,dateLabel:dateLabel(r['next_date']),
            onOpen:blocked?null:()=>onOpen(r),onEdit:blocked?null:()=>onEdit(r),onHearing:blocked?null:()=>onHearing(r));
        })),
      if(tab==0)SliverPadding(padding:EdgeInsets.symmetric(horizontal:wide?24:16),sliver:SliverToBoxAdapter(child:Column(
        crossAxisAlignment:CrossAxisAlignment.start,children:[
          const DeskSection('Continue working',subtitle:'Legal drafts, documents and office work'),
          for(final a in actions.where((a)=>['Drafting studio','Documents','Office tasks and accounts','Court browser'].contains(a.title)))
            Padding(padding:const EdgeInsets.only(bottom:8),child:GlassPanel(padding:const EdgeInsets.all(4),child:ListTile(
              leading:Icon(a.icon,color:scheme.primary),title:Text(a.title),subtitle:Text(a.description),onTap:a.run,trailing:const Icon(Icons.chevron_right)))),
          OutlinedButton.icon(onPressed:commands,icon:const Icon(Icons.grid_view_rounded),label:const Text('All workspace actions')),
        ]))),
      const SliverToBoxAdapter(child:SizedBox(height:28)),
    ]);
    return WorkspaceBackground(child:SafeArea(top:false,child:wide?Row(crossAxisAlignment:CrossAxisAlignment.start,children:[
      SizedBox(width:210,child:DeskDock(selected:tab,wide:true,onSelect:onTab,onCommands:commands)),Expanded(child:content),
    ]):Column(children:[Expanded(child:content),DeskDock(selected:tab,wide:false,onSelect:onTab,onCommands:commands)])));
  }
}

class MatterTabs extends StatelessWidget{
  const MatterTabs({super.key,required this.selected,required this.onSelect});
  final int selected;
  final ValueChanged<int> onSelect;
  @override Widget build(BuildContext context){
    const names=['Overview','Roznama','Documents','Drafts','Connected'];
    return SingleChildScrollView(scrollDirection:Axis.horizontal,child:Row(children:[
      for(var i=0;i<names.length;i++)Padding(padding:const EdgeInsets.only(right:8),child:ChoiceChip(
        label:Text(names[i]),selected:selected==i,onSelected:(_){HapticFeedback.selectionClick();onSelect(i);})),
    ]));
  }
}
"""

HOME=r"""      body: ChamberDesk(
        tab:tab,wide:wide,blocked:blocked,
        brand:prefs.getString('branding_$owner')??tr('Your digital chamber'),
        syncStatus:syncStatus,conflictCount:lastConflicts.length,
        rows:rows,items:orderedMatters(items),active:active,
        query:query,filter:filter,courtFilter:courtFilter,diaryCourt:diaryCourt,
        date:date,diaryDays:diaryDays,
        actions:[
          DeskAction('New case','Register civil, criminal or revenue matter',Icons.add,blocked?null:()=>edit()),
          DeskAction('Drafting studio','Prepare and edit legal drafts',Icons.edit_document,blocked?null:drafting),
          DeskAction('Documents','Import and organize originals',Icons.folder_open_outlined,blocked?null:documents),
          DeskAction('Court browser','Official portals in the private browser',Icons.language,blocked?null:portals),
          DeskAction('Office tasks and accounts','Pending work and fees',Icons.business_center_outlined,blocked?null:office),
          DeskAction('Client directory','Contacts and linked matters',Icons.people_outline,blocked?null:clients),
          DeskAction('Hearing alerts','Past dates and date awaited',Icons.notifications_outlined,blocked?null:hearingAlerts),
          DeskAction('Bulk adjournment','Update multiple scheduled matters',Icons.event_repeat,blocked?null:bulkAdjournment),
          DeskAction('OCR & full-text search','Find text inside indexed documents',Icons.document_scanner_outlined,blocked?null:ocrSearch),
          DeskAction('Annexure compiler','Indexed PDF filing copies',Icons.picture_as_pdf_outlined,blocked?null:annexureCompiler),
          DeskAction('Legal calculators & laws','Limitation, property and statute reference',Icons.calculate_outlined,blocked?null:legalTools),
          DeskAction('Security & Sync Center','Integrity and sync settings',Icons.security,blocked?null:securityCenter),
          DeskAction('Encrypted backup','Export and recover workspace',Icons.backup_outlined,blocked?null:backup),
          DeskAction('Review conflicts','Review local and remote edits',Icons.compare_arrows,blocked?null:reviewConflicts),
          DeskAction('Import cases','Import structured case records',Icons.file_upload_outlined,blocked?null:importCases),
          DeskAction('Export records','Export office records',Icons.file_download_outlined,blocked?null:exportData),
          DeskAction('Notifications','Device notifications',Icons.notifications_active_outlined,blocked?null:notifications),
        ],
        onTab:(v)=>setState(()=>tab=v),onQuery:(v)=>setState(()=>query=v),
        onFilter:(v)=>setState(()=>filter=v),onCourt:(v)=>setState(()=>courtFilter=v),
        onDiaryCourt:(v)=>setState(()=>diaryCourt=v),onDate:(v)=>setState(()=>date=v),
        onPeriod:(v)=>setState(()=>diaryDays=v),
        onNew:()=>edit(),onOpen:detail,onEdit:edit,onHearing:quickHearing,
        onBulk:bulkAdjournment,onAlerts:hearingAlerts,onConflicts:reviewConflicts,dateLabel:readableDate,
      ),
    );
  }

  Future<void> quickHearing(Map<String,Object?> row) async {
    if(editing||syncing||leaving||privacyLocked.value)return;
    editing=true;
    try{
      await Navigator.push(context,MaterialPageRoute(builder:(_)=>HearingForm(
        id:row['id'].toString(),stage:row['stage']?.toString()??'')));
      if(mounted)await refresh();
    }finally{
      editing=false;
      if(mounted)autoSync();
    }
  }

"""

DETAIL=r"""  int section=0;

  Future<void> editMatter() async {
    if(matter==null||privacyLocked.value)return;
    await Navigator.push(context,MaterialPageRoute(builder:(_)=>MatterForm(row:matter!)));
    if(mounted)await load();
  }

  Future<void> openFiles(bool draft) async {
    if(owner==null||privacyLocked.value)return;
    final expectedOwner=owner!;
    await Navigator.push(context,MaterialPageRoute(builder:(_)=>draft
      ?DraftPage(database:db,chamber:prefs.getString('branding_$owner')??'Adv. Sahil Sayyad',initialMatterId:widget.id)
      :DocumentsPage(db:db,owner:expectedOwner,initialMatterId:widget.id,isCurrent:currentSessionGuard())));
    if(mounted)await load();
  }

  Widget linkedContent(bool draft) => FutureBuilder<List<Map<String,Object?>>>(
    future:db.query(draft?'legal_drafts':'case_documents',where:'matter_id=?',whereArgs:[widget.id],orderBy:'updated_at DESC'),
    builder:(context,snapshot){
      if(snapshot.hasError)return const Text('Linked records could not be loaded.');
      if(!snapshot.hasData)return const LinearProgressIndicator();
      final items=snapshot.data!;
      return Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        DeskSection(draft?'Case drafts':'Case documents',subtitle:items.length.toString()+' linked records',
          trailing:IconButton(onPressed:()=>openFiles(draft),icon:const Icon(Icons.open_in_new),tooltip:'Open manager')),
        if(items.isEmpty)DeskEmpty(draft?'No linked drafts':'No linked documents',
          draft?'Create a draft with this matter already selected.':'Import an original into this case.',
          action:FilledButton(onPressed:()=>openFiles(draft),child:Text(draft?'Create draft':'Import document'))),
        for(final r in items)Card(child:ListTile(leading:Icon(draft?Icons.edit_document:Icons.description_outlined),
          title:Text(r['title']?.toString()??'Untitled'),subtitle:Text(r['updated_at']?.toString()??''),
          onTap:()=>openFiles(draft),trailing:const Icon(Icons.chevron_right))),
        if(items.isNotEmpty)OutlinedButton.icon(onPressed:()=>openFiles(draft),icon:const Icon(Icons.folder_open),label:Text(draft?'Open drafting studio':'Manage documents')),
      ]);
    });

  @override
  Widget build(BuildContext context) {
    final m=matter;
    final record=m==null?null:RevenueRecord.decode(field(m,'notes'),field(m,'status'));
    return Scaffold(
      appBar:AppBar(title:const Text('Matter workspace'),actions:[
        if(m!=null)IconButton(onPressed:editMatter,tooltip:'Edit matter',icon:const Icon(Icons.edit_outlined)),
        if(m!=null)IconButton(onPressed:share,tooltip:'Review and share update',icon:const Icon(Icons.ios_share)),
      ]),
      body:loading?const Center(child:CircularProgressIndicator()):m==null
        ?const Center(child:Text('Case not available on this device.'))
        :WorkspaceBackground(child:SafeArea(top:false,child:Center(child:ConstrainedBox(
          constraints:const BoxConstraints(maxWidth:1100),child:ListView(padding:const EdgeInsets.all(16),children:[
            DeskHero(eyebrow:field(m,'number')+'  /  '+lifecycle(m).toUpperCase(),
              title:field(m,'title'),subtitle:field(m,'court'),child:Row(children:[
                Expanded(child:DeskMetric('Next hearing',displayDate(m['next_date']))),
                const SizedBox(width:10),Expanded(child:DeskMetric('Current stage',field(m,'stage'))),
              ])),
            const SizedBox(height:12),Wrap(spacing:8,runSpacing:8,children:[
              FilledButton.icon(onPressed:hearing,icon:const Icon(Icons.event_note),label:const Text('Record hearing')),
              OutlinedButton.icon(onPressed:()=>openFiles(false),icon:const Icon(Icons.folder_open),label:const Text('Documents')),
              OutlinedButton.icon(onPressed:()=>openFiles(true),icon:const Icon(Icons.edit_document),label:const Text('Draft')),
            ]),
            const SizedBox(height:12),ReliefAlerts(row:m,all:true),
            MatterTabs(selected:section,onSelect:(v)=>setState(()=>section=v)),
            if(section==0)...[
              const DeskSection('Case overview',subtitle:'Saved facts and order details'),
              GlassPanel(padding:const EdgeInsets.all(12),child:Column(children:[
                for(final e in {'Court / authority':'court','Client':'client','Stage':'stage','Next hearing':'next_date'}.entries)
                  ListTile(contentPadding:EdgeInsets.zero,title:Text(e.key),subtitle:Text(e.value=='next_date'?displayDate(m[e.value]):field(m,e.value))),
                if(record!=null)for(final e in revenueLabels.entries)
                  if(!reliefLabels.containsKey(e.key)&&(record.fields[e.key]??'').isNotEmpty)
                    ListTile(contentPadding:EdgeInsets.zero,title:Text(e.value),subtitle:Text(record.fields[e.key]!)),
              ])),
              const DeskSection('Private notes'),
              GlassPanel(child:SelectableText(record?.notes.isNotEmpty==true?record!.notes:'No private notes recorded.')),
              TextButton.icon(onPressed:editMatter,icon:const Icon(Icons.edit_outlined),label:const Text('Edit notes or interim relief')),
            ],
            if(section==1)...[
              DeskSection('Personal Roznama',subtitle:history.length.toString()+' recorded events',
                trailing:IconButton(onPressed:hearing,icon:const Icon(Icons.add_circle_outline),tooltip:'Record hearing')),
              if(history.isEmpty)const DeskEmpty('No hearing history','Record a hearing to begin the timeline.'),
              for(final h in history)Padding(padding:const EdgeInsets.only(bottom:8),child:GlassPanel(padding:const EdgeInsets.all(12),child:Row(
                crossAxisAlignment:CrossAxisAlignment.start,children:[
                  Icon(Icons.timeline,color:Theme.of(context).colorScheme.primary),const SizedBox(width:12),
                  Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
                    Text(displayDate(h['hearing_date'])+' · '+field(h,'stage'),style:Theme.of(context).textTheme.titleMedium),
                    const SizedBox(height:8),SelectableText(field(h,'proceedings')),
                    const SizedBox(height:8),Text('Next: '+displayDate(h['next_date']),style:Theme.of(context).textTheme.bodySmall),
                  ])),
                ]))),
            ],
            if(section==2)linkedContent(false),
            if(section==3)linkedContent(true),
            if(section==4)...[
              const SizedBox(height:16),ConnectedMatters(database:db,id:widget.id,openMatter:(id)async{
                await Navigator.push(context,MaterialPageRoute(builder:(_)=>Detail(id:id)));
                if(mounted)await load();
              }),
            ],
            const SizedBox(height:30),
          ]))))),
    );
  }
"""

TEST=r"""import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:adv_sahil_os/workspace_v2.dart';
import 'package:adv_sahil_os/ui.dart';

void main(){
  test('past-date attention ignores archived and awaited cases',(){
    final rows=<MatterRow>[
      {'id':'a','status':'Pending','next_date':'2026-12-10'},
      {'id':'b','status':'Archived','next_date':'2026-12-01'},
      {'id':'c','status':'Pending','next_date':null},
      {'id':'d','status':'Pending','next_date':'2026-12-12'},
    ];
    expect(pastMatters(rows,DateTime(2026,12,12)).map((r)=>r['id']),['a']);
  });
  testWidgets('compact dock navigates and opens command centre',(tester)async{
    glassEffects.value=false;
    var selected=0,commands=0;
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:DeskDock(
      selected:0,wide:false,onSelect:(v)=>selected=v,onCommands:()=>commands++))));
    await tester.tap(find.text('Cases'));
    expect(selected,1);
    await tester.tap(find.text('Workspace'));
    expect(commands,1);
    expect(tester.takeException(),isNull);
    glassEffects.value=true;
  });
}
"""

def once(s,a,b):
    if s.count(a)!=1:
        raise SystemExit('Unexpected workspace anchor: '+a[:100])
    return s.replace(a,b,1)

def apply(root):
    main=root/'lib/main.dart'
    s=main.read_text(encoding='utf-8')
    s=once(s,"import 'security_center.dart';","import 'security_center.dart';\nimport 'workspace_v2.dart';")
    start=s.index('class _Home extends State<Home>')
    end=s.index('class MatterForm extends StatefulWidget',start)
    home=s[start:end]
    a=home.index('      floatingActionButton: FloatingActionButton.extended(')
    b=home.index('  Future<void> bulkAdjournment() async {',a)
    home=home[:a]+HOME+home[b:]
    i=home.index('  Widget metric(String label, int n)')
    home=home[:i]+'}\n\n'
    for method in ['bulkAdjournment','backup','drafting','office','hearingAlerts','securityCenter','annexureCompiler','legalTools','ocrSearch','documents','portals']:
        if 'Future<void> '+method+'(' not in home:
            raise SystemExit('Lost workspace action: '+method)
    s=s[:start]+home+s[end:]
    start=s.index('class _Detail extends State<Detail>')
    end=s.index('class HearingForm extends StatefulWidget',start)
    detail=s[start:end]
    a=detail.index('  @override\n  Widget build(BuildContext context)')
    detail=detail[:a]+DETAIL+'}\n\n'
    s=s[:start]+detail+s[end:]
    s=once(s,"seedColor: const Color(0xffb58a43),","seedColor: const Color(0xff366b6c),")
    s=once(s,"primary: dark ? const Color(0xffe8c68e) : const Color(0xff243c58),","primary: dark ? const Color(0xffa8ded4) : const Color(0xff235b5e),")
    s=once(s,"secondary: dark ? const Color(0xffdfb979) : const Color(0xff8a642c),","secondary: dark ? const Color(0xffb5d2d2) : const Color(0xff4b6969),")
    main.write_text(s,encoding='utf-8')
    ui=root/'lib/ui.dart'
    s=ui.read_text(encoding='utf-8')
    s=once(s,"const appVersion = '1.0 RC1 - Glass UI';","const appVersion = '2.0 Workspace preview';")
    s=once(s,"const [Color(0xff0b1424), Color(0xff203c58), Color(0xff322f35)]","const [Color(0xff0c1820), Color(0xff17343a), Color(0xff243343)]")
    s=once(s,"const [Color(0xffedf3fb), Color(0xffd6e4f3), Color(0xfff7ecd8)]","const [Color(0xfff1f5f3), Color(0xffdce9e7), Color(0xffeef0e8)]")
    s=once(s,"(dark ? const Color(0xe5243b53) : const Color(0xeef7fbff))","(dark ? const Color(0xa520343b) : const Color(0xbaf9fdfb))")
    s=once(s,"(dark ? const Color(0xff243b53) : const Color(0xfff7fbff))","(dark ? const Color(0xff20343b) : const Color(0xfff9fdfb))")
    ui.write_text(s,encoding='utf-8')
    (root/'lib/workspace_v2.dart').write_text(DART,encoding='utf-8')
    (root/'test/workspace_v2_test.dart').write_text(TEST,encoding='utf-8')
    # Keep the original end-to-end smoke tests, adapting navigation assertions
    # to the actual redesigned UI. Do not skip or weaken overflow checks.
    smoke=root/'test/workspace_smoke_test.dart'
    t=smoke.read_text(encoding='utf-8')
    t=once(t,"import 'package:adv_sahil_os/ui.dart';","import 'package:adv_sahil_os/ui.dart';\nimport 'package:adv_sahil_os/workspace_v2.dart';")
    t=once(t,"    expect(find.text('Client directory'), findsOneWidget);", """    expect(find.byType(DeskDock), findsOneWidget);
    expect(tester.widget<DeskDock>(find.byType(DeskDock)).wide, isFalse);
    await tester.tap(find.text('Workspace'));
    await tester.pumpAndSettle();
    expect(find.text('Command centre'), findsOneWidget);
    await tester.enterText(find.descendant(of:find.byType(Dialog),matching:find.byType(TextField)), 'Client directory');
    await tester.pumpAndSettle();
    final clientResult = find.widgetWithText(ListTile, 'Client directory');
    expect(clientResult, findsOneWidget);
    expect(tester.widget<ListTile>(clientResult).onTap, isNotNull);
    expect(tester.takeException(), isNull);
    await tester.tap(find.byTooltip('Close'));
    await tester.pumpAndSettle();""")
    t=once(t,"    expect(find.text('RCS 12/2026 — Sample civil matter'), findsOneWidget);","""    expect(find.text('RCS 12/2026'), findsOneWidget);
    expect(find.text('Sample civil matter'), findsOneWidget);
    expect(find.byType(DeskCase), findsOneWidget);""")
    t=once(t,"    expect(find.byType(NavigationRail), findsOneWidget);","""    expect(find.byType(DeskDock), findsOneWidget);
    expect(tester.widget<DeskDock>(find.byType(DeskDock)).wide, isTrue);""")
    t=once(t,"    expect(find.byType(CalendarDatePicker), findsOneWidget);","""    expect(find.text('Court mode'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('court-diary-date-picker')));
    await tester.pumpAndSettle();
    expect(find.byType(CalendarDatePicker), findsOneWidget);
    expect(tester.takeException(), isNull);
    await tester.tap(find.text('Cancel').last);
    await tester.pumpAndSettle();
    expect(find.byType(CalendarDatePicker), findsNothing);""")
    smoke.write_text(t,encoding='utf-8')
    print('Consolidated workspace shell and integrated matter workspace applied; smoke tests updated.')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    apply(parser.parse_args().source)
