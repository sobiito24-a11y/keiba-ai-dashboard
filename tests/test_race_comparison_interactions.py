"""Check real client sort/filter rules without reranking prediction records."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest


NODE=shutil.which("node")
JS=Path(__file__).parents[1]/"core/game_ui_assets/race_comparison.js"
pytestmark=pytest.mark.skipif(NODE is None,reason="Node.js is required for client rule checks")


def node_check(code):
    script="const assert=require('node:assert/strict');const rules=require("+json.dumps(str(JS))+");\n"+code
    result=subprocess.run([NODE,"-e",script],capture_output=True,text=True,check=False)
    assert result.returncode==0,result.stderr or result.stdout


@pytest.mark.parametrize("kind",["number","rank"])
def test_numeric_sort_preserves_zero_negatives_and_missing_last_both_directions(kind):
    node_check("""
const source=[10,null,-2,2,0,undefined,NaN,Infinity,'3'];
const before=source.slice();
const asc=source.slice().sort((a,b)=>rules.compareValues(a,b,TYPE,'asc'));
const desc=source.slice().sort((a,b)=>rules.compareValues(a,b,TYPE,'desc'));
// Undefined is sorted to the end by Array.sort itself; it still is missing.
assert.deepEqual(asc.slice(0,5),[-2,0,2,10,null]);
assert.deepEqual(desc.slice(0,5),[10,2,0,-2,null]);
for(const value of [null,undefined,NaN,Infinity,'3']){
 assert.equal(rules.compareValues(value,2,TYPE,'asc'),1);
 assert.equal(rules.compareValues(value,2,TYPE,'desc'),1);
}
assert.deepEqual(source,before);
""".replace("TYPE",json.dumps(kind)))


@pytest.mark.parametrize("kind,values,asc",[
    ("text",["馬10","馬2","馬1"],["馬1","馬2","馬10"]),
    ("grade",["D","B","A","C"],["A","B","C","D"]),
    ("boolean",[True,False],[False,True]),
])
def test_text_grade_and_user_checks_use_their_own_sort_types(kind,values,asc):
    node_check("""
const source=VALUES;
const sorted=source.slice().sort((a,b)=>rules.compareValues(a,b,TYPE,'asc'));
assert.deepEqual(sorted,EXPECTED);
assert.deepEqual(source,VALUES);
for(const direction of ['asc','desc']){
 assert.equal(rules.compareValues(null,source[0],TYPE,direction),1);
 assert.equal(rules.compareValues(source[0],null,TYPE,direction),-1);
}
""".replace("VALUES",json.dumps(values,ensure_ascii=False)).replace("TYPE",json.dumps(kind)).replace("EXPECTED",json.dumps(asc,ensure_ascii=False)))


def test_compound_filters_apply_and_keep_exact_prediction_values_immutable():
    node_check("""
const specs={odds:{key:'odds',type:'number'},rest:{key:'rest',type:'number'},
 training:{key:'training',type:'grade'},jockey:{key:'jockey',type:'text'},
 user:{key:'user',type:'boolean'}};
const horses=[
 {no:1,odds:2.1,rest:21,training:'A',jockey:'武豊',user:true,score:91.123456789},
 {no:2,odds:8.6,rest:70,training:'B',jockey:'横山武史',user:true,score:92.2},
 {no:3,odds:null,rest:180,training:'A',jockey:'武豊',user:false,score:99.3}];
const before=JSON.stringify(horses);
const filters={odds:rules.cleanFilter({min:'1',max:'4'},specs.odds),
 rest:rules.cleanFilter({min:'7',max:'30'},specs.rest),
 training:rules.cleanFilter({choice:'A'},specs.training),
 jockey:rules.cleanFilter({text:'武'},specs.jockey),
 user:rules.cleanFilter({choice:'selected'},specs.user)};
assert.deepEqual(horses.filter(h=>Object.entries(filters).every(([key,f])=>rules.matchesFilter(h[key],f,specs[key]))).map(h=>h.no),[1]);
assert.equal(JSON.stringify(horses),before);
assert.equal(horses[0].score,91.123456789);
assert.equal(rules.matchesFilter(null,{presence:'missing'},specs.odds),true);
assert.equal(rules.matchesFilter(0,{presence:'missing'},specs.odds),false);
assert.equal(rules.matchesFilter(null,{presence:'known'},specs.odds),false);
assert.equal(rules.matchesFilter(false,{choice:'unselected'},specs.user),true);
assert.equal(rules.matchesFilter(false,{choice:'selected'},specs.user),false);
""")


def test_past_index_numeric_range_and_condition_text_can_be_combined():
    node_check("""
const spec={key:'run_old',type:'number',text_key:'run_old_condition'};
const filter=rules.cleanFilter({min:'8',max:'15',text:'門別'},spec);
assert.equal(rules.matchesFilter(12,filter,spec,'門別・ダ1000m・右'),true);
assert.equal(rules.matchesFilter(16,filter,spec,'門別・ダ1000m・右'),false);
assert.equal(rules.matchesFilter(12,filter,spec,'東京・芝1600m・左'),false);
assert.equal(rules.matchesFilter(null,filter,spec,'門別・ダ1000m・右'),false);
const name={key:'name',type:'text'};
assert.equal(rules.matchesFilter('テストＡ',{text:'テストa'},name),true);
""")


def test_invalid_or_empty_filters_cannot_silently_change_valid_conditions():
    node_check("""
const spec={key:'odds',type:'number'};
const original={min:1,max:5};
assert.throws(()=>rules.cleanFilter({min:6,max:5},spec),RangeError);
assert.throws(()=>rules.cleanFilter({min:'Infinity'},spec),RangeError);
assert.deepEqual(original,{min:1,max:5});
assert.equal(rules.cleanFilter({presence:'all',min:'',max:''},spec),null);
assert.deepEqual(rules.cleanFilter({presence:'missing',min:1,max:5},spec),{presence:'missing'});
assert.deepEqual(rules.cleanFilter({presence:'missing',min:100,max:1},spec),{presence:'missing'});
assert.deepEqual(rules.cleanFilter({presence:'missing',min:'Infinity'},spec),{presence:'missing'});
assert.equal(rules.cleanFilter({choice:'X'},{key:'training',type:'grade'}),null);
assert.equal(rules.cleanFilter({choice:'AI'},{key:'user',type:'boolean'}),null);
""")


def test_rank_sort_without_verified_ai_rank_uses_horse_number_not_pure_ability():
    node_check("""
const horses = [
 {no:7,values:{research_sabcd:'B',ability_rank:5,research_sabcd_weight_class_score:.69}},
 {no:6,values:{research_sabcd:'B',ability_rank:1,research_sabcd_weight_class_score:.53}},
 {no:5,values:{research_sabcd:'A',ability_rank:9,research_sabcd_weight_class_score:.80}},
 {no:4,values:{research_sabcd:'D',ability_rank:1,research_sabcd_weight_class_score:.25}},
 {no:3,values:{research_sabcd:'D',ability_rank:3,research_sabcd_weight_class_score:.24}},
 {no:2,values:{research_sabcd:'D',ability_rank:null,research_sabcd_weight_class_score:.29}},
 {no:1,values:{research_sabcd:null,ability_rank:1,research_sabcd_weight_class_score:null}}
];
const original=JSON.stringify(horses);
const ascending = horses.slice().sort((a,b)=>rules.compareHorses(a,b,'research_sabcd','text','asc'));
assert.deepEqual(ascending.map(h=>h.no),[5,6,7,2,3,4,1]);
const descending = horses.slice().sort((a,b)=>rules.compareHorses(a,b,'research_sabcd','text','desc'));
// Only tier group reverses; unavailable AI ranks use horse number.
assert.deepEqual(descending.map(h=>h.no),[2,3,4,6,7,5,1]);
const numeric=horses.slice().sort((a,b)=>rules.compareHorses(a,b,'ability_rank','rank','asc'));
assert.deepEqual(numeric.map(h=>h.no).slice(0,4),[1,4,6,3]);
assert.equal(JSON.stringify(horses),original);
""")


def test_rank_sort_without_verified_ai_rank_uses_horse_number():
    node_check("""
const horses=[
 {no:8,values:{research_sabcd:'B',ability_rank:2}},
 {no:3,values:{research_sabcd:'B',ability_rank:2}},
 {no:9,values:{research_sabcd:'B',ability_rank:null}},
 {no:2,values:{research_sabcd:'B',ability_rank:1}},
 {no:5,values:{research_sabcd:'A',ability_rank:null}},
 {no:4,values:{research_sabcd:null,ability_rank:1}}
];
const result=horses.slice().sort((a,b)=>rules.compareHorses(a,b,'research_sabcd','text','asc'));
assert.deepEqual(result.map(h=>h.no),[5,2,3,8,9,4]);
assert.deepEqual(horses.map(h=>h.no),[8,3,9,2,5,4]);
""")


def test_displayed_sabcd_tier_not_unique_model_rank_controls_sort():
    node_check("""
const horses=[
 {no:'16',values:{research_sabcd:'A',research_sabcd_sort:1,ability_rank:1}},
 {no:'8',values:{research_sabcd:'C',research_sabcd_sort:2,ability_rank:6}},
 {no:'9',values:{research_sabcd:'C',research_sabcd_sort:3,ability_rank:7}},
 {no:'14',values:{research_sabcd:'C',research_sabcd_sort:4,ability_rank:2}},
 {no:'11',values:{research_sabcd:'C',research_sabcd_sort:5,ability_rank:10}},
 {no:'2',values:{research_sabcd:'C',research_sabcd_sort:6,ability_rank:11}},
 {no:'12',values:{research_sabcd:'C',research_sabcd_sort:7,ability_rank:13}},
 {no:'3',values:{research_sabcd:'C',ability_rank:null}},
 {no:'1',values:{research_sabcd:'C',ability_rank:0}},
 {no:'5',values:{research_sabcd:'S',ability_rank:15}},
 {no:'7',values:{research_sabcd:'D',ability_rank:3}},
 {no:'6',values:{research_sabcd:'B',ability_rank:12}},
 {no:'4',values:{research_sabcd:null,ability_rank:4}},
 {no:'10',values:{research_sabcd:'C',ability_rank:6}}
];
const before=JSON.stringify(horses);
const order=direction=>horses.slice().sort((a,b)=>rules.compareHorses(a,b,'research_sabcd','grade',direction)).map(h=>h.no);
assert.deepEqual(order('asc'),['5','16','6','1','2','3','8','9','10','11','12','14','7','4']);
assert.deepEqual(order('desc'),['7','1','2','3','8','9','10','11','12','14','6','16','5','4']);
assert.equal(JSON.stringify(horses),before);
""")


def test_independent_ai_sort_is_opt_in_numeric_and_read_only():
    node_check("""
const horses=[
 {no:'1',values:{research_sabcd:'B',ability_rank:1,independent_ai_rank:3}},
 {no:'2',values:{research_sabcd:'B',ability_rank:2,independent_ai_rank:1}},
 {no:'3',values:{research_sabcd:'B',ability_rank:3,independent_ai_rank:2}},
 {no:'4',values:{research_sabcd:'A',ability_rank:4,independent_ai_rank:null}}
];
const before=JSON.stringify(horses);
const order=(key,type,direction)=>horses.slice().sort((a,b)=>rules.compareHorses(a,b,key,type,direction)).map(h=>h.no);
assert.deepEqual(order('independent_ai_rank','rank','asc'),['2','3','1','4']);
assert.deepEqual(order('independent_ai_rank','rank','desc'),['1','3','2','4']);
assert.deepEqual(order('ability_rank','rank','asc'),['1','2','3','4']);
assert.deepEqual(order('research_sabcd','grade','asc'),['4','2','3','1']);
assert.equal(JSON.stringify(horses),before);
""")


def test_header_inset_tracks_page_scroll_and_stays_inside_table():
    node_check("""
assert.equal(rules.headerInset(100,700,50,60),0);
assert.equal(rules.headerInset(-120,480,50,60),180);
assert.equal(rules.headerInset(-570,30,50,0),550);
assert.equal(rules.headerInset(-600,0,50,60),0);
assert.equal(rules.headerInset(0,10,50,5),0);
assert.equal(rules.headerInset(NaN,600,50,0),0);
""")


def test_shared_selection_syncs_matchup_and_lineup_in_both_directions():
    node_check("""
function input(dataset) {
 const row={selected:false,classList:{toggle:(_name,checked)=>{row.selected=checked;}}};
 return {dataset,checked:false,row,closest:()=>row,addEventListener:(_event,fn)=>{},change:null,
   ...{addEventListener(_event,fn){this.change=fn;}}};
}
const main1=input({userCheck:'1'}), main2=input({userCheck:'2'});
const matchup1=input({matchupCheck:'1'}), matchup2=input({matchupCheck:'2'});
const inputs=[main1,main2,matchup1,matchup2];
const horses=new Map([['1',{}],['2',{}]]);
const selection=new Set(['2']);
const refresh=()=>rules.syncUserChecks(inputs,selection);
rules.bindUserChecks(inputs,horses,selection,refresh);
refresh();
assert.deepEqual(inputs.map(i=>i.checked),[false,true,false,true]);
main1.checked=true; main1.change();
assert.deepEqual(inputs.map(i=>i.checked),[true,true,true,true]);
assert.equal(matchup1.row.selected,true);
matchup2.checked=false; matchup2.change();
assert.deepEqual([...selection],['1']);
assert.equal(main2.checked,false);
assert.equal(main2.row.selected,false);
matchup1.checked=false; matchup1.change();
assert.equal(main1.checked,false);
main2.checked=true; main2.change();
selection.clear(); refresh();
assert.deepEqual(inputs.map(i=>i.checked),[false,false,false,false]);
""")

def test_running_sort_counts_coverage_and_missing():
    node_check("""
const horses=[
 {no:1,values:{running_late_count:1,running_late_n:1}},
 {no:2,values:{running_late_count:2,running_late_n:3}},
 {no:3,values:{running_late_count:null,running_late_n:0}},
 {no:4,values:{running_late_count:1,running_late_n:3}},
 {no:5,values:{running_late_count:0,running_late_n:3}}
];
const order=d=>horses.slice().sort((a,b)=>rules.compareHorses(a,b,'running_late_count','number',d)).map(h=>h.no);
assert.deepEqual(order('desc'),[2,4,1,5,3]);
assert.deepEqual(order('asc'),[5,4,1,2,3]);
""")


def test_axis_checkbox_uses_pickup_rows_even_if_condition_hits_differ():
    js = JS.with_name("axis_panel.js").read_text(encoding="utf-8")
    selection = js[js.index("    const key = r => Number"):js.index("    const picked=renderPicks")] + js[js.index("    const shown = only.checked"):js.index("    find('.ax-tools strong')")]
    node_check("""
const rows=[3,10,6,9].map((no,i)=>({no,ai:[1,2,5,9][i]}));
const picked=rows.slice(0,3), only={checked:true}, sort={value:'ai'};
const ai=r=>r.ai, layer=r=>null;
const conditions=[['','',r=>[6,9].includes(r.no)]];
function view(selected=-1){
""" + selection + """
  return shown.map(r=>r.no);
}
assert.deepEqual(view(),[3,10,6]);
sort.value='no';
assert.deepEqual(view(),[3,6,10]);
only.checked=false;
assert.deepEqual(view(0),[6,9]);
assert.deepEqual(view(),[3,6,9,10]);
""")


def test_axis_review_keeps_original_group_and_requires_known_weight():
    js = JS.with_name("axis_panel.js").read_text(encoding="utf-8")
    node_check("""
const data={centralFlat:false}, ai=r=>r.ai, layer=r=>r.layer, high=n=>n>=1 && n<=3;
""" + js[js.index("  const fields={ability:"):js.index("  function syncLeaders")] + """
const r={ai:3,leaders:{distance:3},pick:{last:"2着",corner:11},delta:-3};
assert.equal(classify(r).group,5);
assert.equal(classify({...r,delta:null}),null);
assert.equal(classify({...r,delta:-1}),null);
assert.equal(classify({...r,leaders:{}}),null);
const promoted=classify({...r,pure:2});
assert.equal(promoted.group,1);
assert(promoted.notes.includes('前走比 斤量-3kg'));
const ninth={ai:9,pure:1,pick:{corner:14,star:2},leaders:{ability:1,course:3,star:2}};
assert.equal(classify(ninth).group,4);
assert(!classify(ninth).notes.join('').includes('4角'));
const front=classify({ai:2,leaders:{},pick:{last:'1着',corner:3}});
assert.equal(front.group,1);
assert.deepEqual(front.notes,['前走1着']);
assert.equal(classify({...ninth,leaders:{ability:1}}),null);
assert.equal(classify({...ninth,ai:5,layer:2}).group,2);
const late={ai:6,pure:2,layer:5,pick:{last:'2着'},leaders:{}};
assert.equal(classify(late),null);
data.centralFlat=true;
assert.equal(classify(late).group,6);
assert.equal(classify({...late,ai:7}),null);
const runners=Array.from({length:7},(_,i)=>({no:String(i+1),ai:i+1,layer:7-i,pick:{},leaders:{}}));
runners[5].leaders.course=2;
runners[5].pick.corner=4;
runners[6].leaders={gain:1,jockey_place_rate:3};
const picks=[{r:runners[0],group:0}];
const plan=compareFive(runners,picks,'nar');
assert.equal(plan.add.no,'7');
assert.equal(plan.drop.no,'5');
assert(plan.hold);
assert(!compareFive(runners,picks,'jra').hold);
assert.equal(compareFive(runners.slice(0,6),picks,'nar').add.no,'6');
assert.equal(compareFive(runners.slice(0,4),picks,'nar'),null);
assert.equal(compareFive([...runners,runners[0]],picks,'nar'),null);
""")


def test_axis_comparison_tolerates_previous_panel_markup():
    js = JS.with_name("axis_panel.js").read_text(encoding="utf-8")
    node_check("const find = () => null;\n" +
               js[js.index("  function showComparison("):js.index("  function syncLeaders(")] +
               "\nassert.doesNotThrow(()=>showComparison([]));")
