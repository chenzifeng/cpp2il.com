'use strict';
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const script = fs.readFileSync('assets/language-detect.js','utf8');
const links = Object.entries({'zh-CN':'/','en':'/en/','zh-TW':'/zh-tw/','ja':'/ja/','es':'/es/','x-default':'/'}).map(([hreflang,path])=>({hreflang,href:'https://cpp2il.com'+path}));
function run(path, languages, preference=null, manual=null, restricted=false) {
  const u = new URL(path,'http://localhost:8080');
  const result={redirect:null,history:null,saved:preference};let listener;
  vm.runInNewContext(script,{
    URL, location:{href:u.href,origin:u.origin,pathname:u.pathname,replace:v=>result.redirect=v},
    navigator:{languages,language:languages[0]},
    localStorage:{getItem:()=>{if(restricted)throw Error('denied');return result.saved},setItem:(k,v)=>{if(restricted)throw Error('denied');result.saved=v}},
    history:{state:null,replaceState:(a,b,v)=>result.history=v},
    document:{querySelectorAll:()=>links,addEventListener:(name,fn)=>listener=fn}
  });
  if(manual) listener({target:{closest:()=>({dataset:{siteLocale:manual}})}});
  return result;
}
assert.equal(run('/', ['ja-JP']).redirect,'/ja/');
assert.equal(run('/', ['es-MX']).redirect,'/es/');
assert.equal(run('/', ['zh-Hant-HK']).redirect,'/zh-tw/');
assert.equal(run('/', ['zh-Hans-CN']).redirect,null);
assert.equal(run('/', ['de-DE','ja']).redirect,'/ja/');
assert.equal(run('/', ['de-DE']).redirect,'/en/');
assert.equal(run('/', ['ja'],'en').redirect,'/en/');
assert.equal(run('/?lang=zh-CN',['ja'],'en').saved,'zh-cn');
assert.equal(run('/?lang=zh-CN',['ja'],'en').history,'/');
assert.equal(run('/?utm_source=search#demo',['es']).redirect,'/es/?utm_source=search#demo');
assert.equal(run('/ja/',['en'],'es').redirect,null);
assert.equal(run('/qa.html',['ja']).redirect,null);
assert.equal(run('/public/news/',['ja']).redirect,null);
assert.equal(run('/en/',['ja'],null,'zh-CN').saved,'zh-cn');
assert.equal(run('/', ['es'],null,null,true).redirect,'/es/');
console.log('PASS 15 language detection scenarios');
