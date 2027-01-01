ObjC.import('Foundation');
function rd(p){return $.NSString.stringWithContentsOfFileEncodingError(p,4,null).js}
function run(a){
 var R=a[0]+'/',h=rd(R+'index.html'),o=[],G=this;
 var js=h.split('<script>').slice(1).map(function(x){return x.split('</script>')[0]}).join('\n');
 var W=JSON.parse(rd(R+'data/weeks.json')),C=JSON.parse(rd(R+'data/cities.json')),T=JSON.parse(rd(R+'data/text.json'));
 var api=new Function('window','document','localStorage','navigator','T','W','C',Object.keys(T).map(function(k){return 'var '+k+'=T.'+k+';'}).join('')+js+';WEEKS=W;CITIES=C;return {sunLon,calcAscendant,tzOffset,weekKey,getMon,getTransitingPlanets,getWeeklyData,buildUser,addDays,setU:function(u){USER=u}};')({addEventListener:function(){}},{getElementById:function(){return null}},{getItem:function(){return 'zh'}},{language:'zh'},T,W,C);
 var M={Jan:0,Feb:1,Mar:2,Apr:3,May:4,Jun:5,Jul:6,Aug:7,Sep:8,Oct:9,Nov:10,Dec:11},mx=0,n=0;
 rd(R+'data/raw/jpl/Sun.txt').split('\n').forEach(function(l){var m=l.match(/^ (\d{4})-(\w{3})-(\d\d) 00:00, , ,\s*([\d.]+)/);if(!m)return;var d=Math.abs((api.sunLon(Date.UTC(+m[1],M[m[2]],+m[3]))-+m[4]+540)%360-180);mx=Math.max(mx,d);n++;});
 o.push('太陽公式 vs JPL：'+n+' 天，最大差 '+mx.toFixed(4)+' 度');
 function asc(y,mo,d,hh,mi,z,la,lo){var L=Date.UTC(y,mo-1,d,hh,mi),t=api.tzOffset(z,L);return 'UTC'+t+' 上升 '+api.calcAscendant(L-t*36e5,la,lo).toFixed(1)}
 o.push('日出測試 台北夏至(約90) '+asc(1990,6,21,5,5,'Asia/Taipei',25.04,121.52));
 o.push('日出測試 台北春分(約0/360) '+asc(2000,3,20,6,3,'Asia/Taipei',25.04,121.52));
 o.push('日出測試 倫敦夏至(約90) '+asc(2000,6,21,4,43,'Europe/London',51.5,-.12));
 o.push('台灣 1975/7 夏令時間(應 9)：'+api.tzOffset('Asia/Taipei',Date.UTC(1975,6,1,12)));
 var bad=0,wk=api.getMon('2027-01-01'),first=wk,c=0;
 while(W[api.weekKey(wk)]&&c<60){var r=W[api.weekKey(wk)];if(r.monday!==wk)bad++;for(var s=0;s<12;s++){var k={};for(var i=0;i<12;i++)api.getTransitingPlanets(wk,s,i).forEach(function(p){k[p.name]=1});if(Object.keys(k).length!==10)bad++;}if(api.getWeeklyData(wk,3,0).daily.length!==7)bad++;c++;wk=api.getMon(api.addDays(wk,7));}
 o.push('2027/1/1 所屬週 '+first+'；連續 '+c+' 週 × 12 上升，十顆星（含月亮）缺漏或對錯週：'+bad);
 var old=api.buildUser({name:'x',dv:'1990-06-21',tv:'05:05',city:'台北',lat:25.04,lon:121.52,tz:8,sun:2,ris:8});
 o.push('舊存檔重算：太陽 '+T.SIGNS_ZH[old.sun]+'、上升 '+T.SIGNS_ZH[old.ris]+' '+old.risDeg+'°（1990-06-21 05:05）');
 return o.join('\n');
}
