// 本命星盤核對：網頁的內插結果 vs NASA JPL 在任意時刻的官方值。用法：osascript -l JavaScript tools/check_natal.js "$PWD"
ObjC.import('Foundation');
function rd(p){return $.NSString.stringWithContentsOfFileEncodingError(p,4,null).js}
function run(a){var R=a[0]+'/',h=rd(R+'index.html'),js=h.split('<script>').slice(1).map(function(x){return x.split('</script>')[0]}).join('\n');
 var api=new Function('window','document','localStorage','navigator',js+';return{natalLon:natalLon,meanNode:meanNode,w180:w180};')({addEventListener:function(){}},{getElementById:function(){return null}},{getItem:function(){return 'zh'}},{language:'zh'});
 var M={Jan:0,Feb:1,Mar:2,Apr:3,May:4,Jun:5,Jul:6,Aug:7,Sep:8,Oct:9,Nov:10,Dec:11},o=[],worst=0;
 ['Moon','Mercury','Venus','Mars','Jupiter','Pluto','Chiron'].forEach(function(b){var mx=0,n=0;rd(R+'data/raw/jpl_check/'+b+'.txt').split('\n').forEach(function(l){var m=l.match(/^ (\d{4})-(\w{3})-(\d\d) (\d\d):(\d\d)(?::([\d.]+))?, *\w?, *\w?, *([\d.]+)/);if(!m)return;var t=Date.UTC(+m[1],M[m[2]],+m[3],+m[4],+m[5])+(+(m[6]||0))*1e3,y=Math.floor(+m[1]/10)*10,d=JSON.parse(rd(R+'data/natal/'+y+'.json'));mx=Math.max(mx,Math.abs(api.w180(api.natalLon(d[b],t)-+m[7])));n++;});worst=Math.max(worst,mx);o.push(b+' '+n+' 個時刻，最大差 '+mx.toFixed(4)+' 度');});
 o.push((worst<0.05?'PASS':'FAIL')+' 本命星曆內插，容許 0.05 度');o.push('平均北交點 2000-01-01 12:00 UTC（Meeus 常數 125.0445）：'+api.meanNode(Date.UTC(2000,0,1,12)).toFixed(4));return o.join('\n');}
