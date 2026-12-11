"""Phase 9: legal arithmetic and a sourced starter criminal-law cross-reference."""
from pathlib import Path
import argparse

DART=r"""import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'glass_choice.dart';

const courtFeeSource = 'Maharashtra Court-fees Act, Schedule I Article 1 (published text as on 9 May 2024). Verify amendments and valuation before filing.';
const mappingSource = 'NCRB Sankalan corresponding section tables: https://www.ncrb.mha.gov.in/uploads/SankalanPortal/Index.html';

DateTime dayUtc(DateTime d)=>DateTime.utc(d.year,d.month,d.day);
String dayText(DateTime d)=>d.toIso8601String().split('T').first;
DateTime plusDays(DateTime d,int n)=>dayUtc(d).add(Duration(days:n));
DateTime plusMonths(DateTime d,int n){
  final first=DateTime.utc(d.year,d.month+n,1);
  final last=DateTime.utc(first.year,first.month+1,0).day;
  return DateTime.utc(first.year,first.month,math.min(d.day,last));
}

/// Whole rupee valuation, each commenced slab unit is charged.
int maharashtraFee(int value){
  if(value<0 || value>1000000000000)throw ArgumentError('Invalid valuation');
  var fee=200;
  var lower=1000;
  const slabs=<List<int>>[
    [5000,100,12],[10000,100,15],[20000,500,75],
    [30000,1000,100],[50000,2000,100],[100000,5000,150],
    [1100000,10000,200],[1000000000000,100000,1200],
  ];
  for(final s in slabs){
    final delta=math.max(0,math.min(value,s[0])-lower);
    fee+=((delta+s[1]-1)~/s[1])*s[2];
    lower=s[0];
    if(value<=lower)break;
  }
  return math.min(300000,fee);
}

/// User selects the legally applicable period and confirms excludable days.
DateTime limitationDate(DateTime start,int period,{bool years=false,int copyDays=0}){
  if(period<=0 || period>5000 || copyDays<0 || copyDays>5000)throw ArgumentError('Invalid period');
  if(years && period>100)throw ArgumentError('Invalid years');
  return plusDays(years?plusMonths(start,period*12):plusDays(start,period),copyDays);
}

/// Receipt of bank information and receipt/service of notice are separate dates.
Map<String,DateTime> chequeDeadlines(DateTime bankInfo,DateTime noticeReceipt){
  final bank=dayUtc(bankInfo),receipt=dayUtc(noticeReceipt);
  if(receipt.isBefore(bank))throw ArgumentError('Notice receipt precedes bank information');
  final grace=plusDays(receipt,15);
  final cause=plusDays(grace,1);
  return {'Notice dispatch deadline':plusDays(bank,30),'Payment deadline':grace,
    'Cause of action / earliest complaint':cause,'Ordinary complaint deadline':plusMonths(cause,1)};
}

double shareSqm(double amount,String unit,int numerator,int denominator){
  const units={'Hectare':10000.0,'Are':100.0,'Acre':4046.8564224,
    'Guntha':101.17141056,'Square metre':1.0,'Square foot':0.09290304};
  if(!amount.isFinite||amount<0||numerator<0||denominator<=0||numerator>denominator||
      !units.containsKey(unit))throw ArgumentError('Invalid area or share');
  final result=amount*units[unit]!*numerator/denominator;
  if(!result.isFinite)throw ArgumentError('Area too large');
  return result;
}

const lawRows=<List<String>>[
  ['IPC 302','BNS 103','Punishment for murder'],
  ['IPC 306','BNS 108','Abetment of suicide'],
  ['IPC 307','BNS 109','Attempt to murder'],
  ['IPC 323','BNS 115(2)','Voluntarily causing hurt'],
  ['IPC 379','BNS 303','Theft'],
  ['IPC 406','BNS 316','Criminal breach of trust'],
  ['IPC 420','BNS 318','Cheating'],
  ['IPC 498A','BNS 85','Cruelty by husband or relatives'],
  ['CrPC 144','BNSS 163','Urgent orders in nuisance or apprehended danger'],
  ['CrPC 145','BNSS 164','Land or water dispute likely to breach peace'],
  ['CrPC 151','BNSS 170','Preventive arrest'],
  ['CrPC 154','BNSS 173','Information in cognizable cases'],
  ['CrPC 173','BNSS 193','Police report after investigation'],
  ['IEA 5','BSA 3','Evidence of facts in issue and relevant facts'],
  ['IEA 6','BSA 4','Same transaction'],
  ['IEA 7','BSA 5','Occasion, cause or effect of facts'],
];

class LegalToolsPage extends StatefulWidget{
  const LegalToolsPage({super.key});
  @override State<LegalToolsPage> createState()=>_LegalToolsState();
}
class _LegalToolsState extends State<LegalToolsPage>{
  String tool='fee',category='full',unit='Hectare',period='30',result='';
  final amount=TextEditingController(),numerator=TextEditingController(text:'1'),
    denominator=TextEditingController(text:'1'),copyDays=TextEditingController(text:'0'),
    query=TextEditingController(),rate=TextEditingController(text:'0'),
    interestDays=TextEditingController(text:'0');
  DateTime? start,second;
  bool copyConfirmed=false;
  @override void dispose(){
    for(final c in [amount,numerator,denominator,copyDays,query,rate,interestDays]){c.dispose();}
    super.dispose();
  }
  void reset(){result='';}
  Future<void> pick(bool other)async{
    final d=await showDatePicker(context:context,initialDate:(other?second:start)??DateTime.now(),
      firstDate:DateTime(1900),lastDate:DateTime(2200,12,31));
    if(d!=null&&mounted)setState((){if(other){second=d;}else{start=d;}reset();});
  }
  Widget field(TextEditingController c,String label,{bool decimal=false})=>Padding(
    padding:const EdgeInsets.only(bottom:10),child:TextField(controller:c,
      keyboardType:TextInputType.numberWithOptions(decimal:decimal),
      onChanged:(_)=>setState(reset),decoration:InputDecoration(labelText:label)));
  Widget dateField(String label,DateTime? d,bool other)=>ListTile(
    title:Text(label),subtitle:Text(d==null?'Choose date':dayText(d)),
    trailing:const Icon(Icons.calendar_month),onTap:()=>pick(other));
  void calculate(){
    try{
      String out;
      if(tool=='fee'){
        final value=int.parse(amount.text.trim());
        final full=maharashtraFee(value);
        out='Article 1 scale: ₹$full\nEstimated applicable fee: ₹'+
          (category=='half'?(full/2).toStringAsFixed(2):full.toString())+
          '\n\n'+courtFeeSource;
      }else if(tool=='limit'){
        if(start==null)throw ArgumentError('Select the starting date');
        final days=int.parse(copyDays.text);
        if(days>0&&!copyConfirmed)throw ArgumentError('Confirm legally excludable copy days');
        final years=period.endsWith('y');
        final n=int.parse(period.replaceAll('y',''));
        out='Ordinary deadline: '+dayText(limitationDate(start!,n,years:years,copyDays:days))+
          '\nExcludable copy days entered: $days\nCheck Section 4 court closures, Section 12 and special statute; no automatic condonation.';
      }else if(tool=='cheque'){
        if(start==null||second==null)throw ArgumentError('Choose both receipt dates');
        out=chequeDeadlines(start!,second!).entries.map((e)=>e.key+': '+dayText(e.value)).join('\n')+
          '\n\nNI Act §§138, 142; one calendar month, not fixed 30 days. Verify dispatch, service, cheque validity, court holidays and any condonation.';
      }else if(tool=='land'){
        final sqm=shareSqm(double.parse(amount.text),unit,int.parse(numerator.text),int.parse(denominator.text));
        out='Share area\n'+(sqm/10000).toStringAsFixed(6)+' hectare\n'+(sqm/100).toStringAsFixed(4)+' are\n'+
          (sqm/4046.8564224).toStringAsFixed(6)+' acre\n'+(sqm/101.17141056).toStringAsFixed(4)+' guntha\n'+
          sqm.toStringAsFixed(3)+' sq m\n'+(sqm/0.09290304).toStringAsFixed(3)+' sq ft';
      }else{
        final principal=double.parse(amount.text),annual=double.parse(rate.text),days=int.parse(interestDays.text);
        if(!principal.isFinite||!annual.isFinite||principal<0||annual<0||days<0||days>100000)throw ArgumentError('Invalid inputs');
        final interest=principal*annual*days/36500;
        if(!interest.isFinite)throw ArgumentError('Amount too large');
        out='Simple interest: ₹'+interest.toStringAsFixed(2)+'\nTotal: ₹'+(principal+interest).toStringAsFixed(2)+
          '\nUser-entered rate; not a determination of legally recoverable interest.';
      }
      setState(()=>result=out);
    }catch(e){setState(()=>result=e is ArgumentError?e.message.toString():'Enter valid numbers and dates.');}
  }
  @override Widget build(BuildContext context)=>Scaffold(
    appBar:AppBar(title:const Text('Legal calculators & law reference')),
    body:ListView(padding:const EdgeInsets.all(16),children:[
      GlassChoiceField<String>(label:'Tool',value:tool,options:const{
        'fee':'Maharashtra court fees','limit':'Limitation / certified copy',
        'cheque':'NI Act cheque dishonour','land':'Land area and share',
        'interest':'Simple interest','law':'IPC / CrPC / IEA correspondence'},
        onChanged:(v)=>setState((){tool=v;start=null;second=null;reset();})),
      const SizedBox(height:12),
      if(tool=='fee')...[
        const Text(courtFeeSource),
        const SizedBox(height:8),
        GlassChoiceField<String>(label:'Fee basis',value:category,options:const{
          'full':'Full Article 1 scale (money claim / eligible appeal)',
          'half':'Half Article 1 scale (only where legally applicable)'},onChanged:(v)=>setState((){category=v;reset();})),
        const SizedBox(height:8),field(amount,'Legally determined valuation (whole rupees)'),
        const Text('Other states, partition, declaration, probate and succession require their own verified valuation and schedule. Not calculated here.'),
      ],
      if(tool=='limit')...[
        dateField('Date from which limitation runs',start,false),
        GlassChoiceField<String>(label:'Applicable period',value:period,options:const{
          '30':'30 days','60':'60 days','90':'90 days','1y':'1 year','3y':'3 years','12y':'12 years'},
          onChanged:(v)=>setState((){period=v;reset();})),
        const SizedBox(height:8),field(copyDays,'Verified time requisite for copy (days)'),
        CheckboxListTile(value:copyConfirmed,onChanged:(v)=>setState((){copyConfirmed=v??false;reset();}),
          title:const Text('Section 12 exclusion applies; days verified from copy record')),
        const Text('Do not automatically exclude time before applying, avoidable delay or overlapping periods.'),
      ],
      if(tool=='cheque')...[
        dateField('Date payee received bank dishonour information',start,false),
        dateField('Date drawer received notice (actual / legally established)',second,true),
        const Text('Does not assume dispatch date equals service date. No complaint deadline until service is established.'),
      ],
      if(tool=='land')...[
        GlassChoiceField<String>(label:'Input unit',value:unit,options:{for(final x in ['Hectare','Are','Acre','Guntha','Square metre','Square foot'])x:x},
          onChanged:(v)=>setState((){unit=v;reset();})),
        const SizedBox(height:8),field(amount,'Total area',decimal:true),field(numerator,'Share numerator'),field(denominator,'Share denominator'),
      ],
      if(tool=='interest')...[field(amount,'Principal (₹)',decimal:true),field(rate,'Annual simple rate (%)',decimal:true),field(interestDays,'Number of days')],
      if(tool!='law')...[
        FilledButton(onPressed:calculate,child:const Text('Calculate')),
        if(result.isNotEmpty)Card(child:Padding(padding:const EdgeInsets.all(16),child:SelectableText(result))),
      ]else...[
        const Text('Selected section-level correspondences, not identical statutory wording. Verify sub-sections, changes and transitional applicability.'),
        const SizedBox(height:8),
        TextField(controller:query,onChanged:(_)=>setState((){}),decoration:const InputDecoration(labelText:'Search old or new section / subject',prefixIcon:Icon(Icons.search))),
        for(final row in lawRows.where((r)=>r.join(' ').toLowerCase().contains(query.text.trim().toLowerCase())))
          Card(child:ListTile(title:Text(row[0]+' ↔ '+row[1]),subtitle:Text(row[2]),
            trailing:IconButton(tooltip:'Copy correspondence',icon:const Icon(Icons.copy),onPressed:()async{
              await Clipboard.setData(ClipboardData(text:row[0]+' ↔ '+row[1]+' — '+row[2]));
              if(context.mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Copied. Verify applicable provision.')));
            }))),
        const SelectableText(mappingSource),
      ],
    ]));
}
"""

TEST=r"""import 'package:flutter_test/flutter_test.dart';
import 'package:adv_sahil_os/legal_tools.dart';
void main(){
  test('Maharashtra Article 1 commenced slabs and ceiling',(){
    expect(maharashtraFee(1000),200);
    expect(maharashtraFee(1001),212);
    expect(maharashtraFee(5000),680);
    expect(maharashtraFee(5001),695);
    expect(maharashtraFee(10000),1430);
    expect(maharashtraFee(1100000),26430);
    expect(maharashtraFee(1000000000),300000);
    expect(()=>maharashtraFee(-1),throwsArgumentError);
  });
  test('calendar periods and cheque dates',(){
    expect(dayText(plusMonths(DateTime(2028,1,31),1)),'2028-02-29');
    expect(dayText(limitationDate(DateTime(2026,12,1),30,copyDays:2)),'2027-01-02');
    final dates=chequeDeadlines(DateTime(2026,12,1),DateTime(2026,12,15));
    expect(dayText(dates['Notice dispatch deadline']!),'2026-12-31');
    expect(dayText(dates['Payment deadline']!),'2026-12-30');
    expect(dayText(dates['Cause of action / earliest complaint']!),'2026-12-31');
    expect(dayText(dates['Ordinary complaint deadline']!),'2027-01-31');
  });
  test('area share and unit arithmetic',(){
    expect(shareSqm(1,'Hectare',3,16),1875);
    expect(shareSqm(40,'Guntha',1,1),closeTo(4046.8564224,0.00001));
    expect(()=>shareSqm(1,'Acre',1,0),throwsArgumentError);
  });
}
"""

def once(s,a,b):
    if s.count(a)!=1:
        raise SystemExit('Unexpected legal tools anchor: '+a.strip()[:100])
    return s.replace(a,b,1)

def apply(root):
    main=root/'lib/main.dart'
    s=main.read_text(encoding='utf-8')
    s=once(s,"import 'ocr_search.dart';","import 'ocr_search.dart';\nimport 'legal_tools.dart';")
    s=once(s,"""                                  moduleTile(
                                    'OCR & full-text search',""","""                                  moduleTile(
                                    'Legal calculators & laws',
                                    Icons.calculate_outlined,
                                    legalTools,
                                  ),
                                  moduleTile(
                                    'OCR & full-text search',""")
    s=once(s,"  Future<void> ocrSearch() async {","""  Future<void> legalTools() async {
    if (editing || syncing || leaving) return;
    editing = true;
    try {
      await Navigator.of(context).push(MaterialPageRoute(builder: (_) => const LegalToolsPage()));
    } finally {
      editing = false;
      if (mounted) autoSync();
    }
  }

  Future<void> ocrSearch() async {""")
    main.write_text(s,encoding='utf-8')
    (root/'lib/legal_tools.dart').write_text(DART,encoding='utf-8')
    (root/'test/legal_tools_test.dart').write_text(TEST,encoding='utf-8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    apply(parser.parse_args().source)
