exports.fp=function(sheet){const m=sheet.toUpperCase().match(/^0?(\d\d)([A-P])(\d\d)([A-H])?/);if(!m)return null;
 const ser=+m[1];const lat0={30:40,31:44,40:40,41:44}[ser],lon0={30:72,31:72,40:80,41:80}[ser];if(lat0==null)return null;
 const a='ABCDEFGHIJKLMNOP'.indexOf(m[2]),ar=Math.floor(a/4),ac=ar%2?a%4:3-a%4;
 let s=+m[3]-1,sr=Math.floor(s/4),sc=sr%2?s%4:3-s%4;
 let la=lat0+ar+sr*.25,lo=-(lon0+8)+ac*2+sc*.5,h=.25,w=.5;
 if(m[4]){const q='ABCDEFGH'.indexOf(m[4]),qr=Math.floor(q/4),qc=qr%2?q%4:3-q%4;la+=qr*.125;lo+=qc*.125;h=w=.125}
 return [la,lo,la+h,lo+w]}
