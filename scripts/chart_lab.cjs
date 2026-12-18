/* A local chart and note editor for UI Automation and visual grounding tests. */
const {chromium}=require('playwright'),fs=require('node:fs')
const root=process.argv[2]
const chart='<!doctype html><meta charset="UTF-8"><title>星图工作表 08</title><style>'+
'body{color:#163653;margin:32px;font:17px "Microsoft YaHei"}button,input{font:inherit;background:white;color:inherit;border:1px solid #aac4dc;padding:10px 16px;margin:4px;cursor:pointer}button[aria-pressed=true]{color:white;background:#105da4}.sheet{position:relative;width:690px;border:1px solid #aac4dc;padding:22px;margin:16px 4px}.legend{position:absolute;color:#155ea8;font-weight:bold}.bottom{bottom:10px;left:280px}.right{top:145px;right:15px}h2{margin-top:6px}svg{width:500px;height:169px;margin-bottom:24px}#status{margin:12px 4px;color:#02614a;font-weight:600}</style>'+
'<h2>工作表 · 季度营收</h2><div id="tools"><button>折线图</button><button>柱状图</button><button>图例靠右</button><button>图例底部</button><button>撤销</button></div>'+
'<div class="sheet"><svg viewBox="0 0 500 170"><path stroke="#b8cdde" fill="none" d="M5 2V155H480"/><path id="lines" stroke-width="5" stroke="#2580ce" fill="none" d="M12 112L152 54L293 78L444 24"/><path id="bars" fill="#2a91de" d="M28 155V110H86V155M148 155V56H206V155M266 155V78H324V155M386 155V24H444V155"/></svg><div id="legend" class="legend">■ 营收</div></div><div id="status"></div><script>'+
'const state=[["折线图","图例底部"]]; function draw(){const [shape,pos]=state.at(-1);document.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",[shape,pos].includes(b.innerText)));document.querySelector("#lines").style.display=shape==="折线图"?"block":"none";document.querySelector("#bars").style.display=shape==="柱状图"?"block":"none";document.querySelector("#legend").className="legend "+(pos==="图例底部"?"bottom":"right");document.querySelector("#status").innerText="当前设置 · "+shape+" · "+pos;}function apply(t){const [s,p]=state.at(-1);if(t==="撤销"){if(state.length>1)state.pop()}else state.push(t.startsWith("图例")?[s,t]:[t,p]);draw();console.log("LAB "+t)}document.querySelectorAll("button").forEach(b=>b.onclick=()=>apply(b.innerText));window.onkeydown=e=>{if(e.ctrlKey&&e.key==="z"){apply("撤销");e.preventDefault()}};draw()</script>';
(async()=>{
 const b=await chromium.launch({channel:'chrome',headless:false,args:['--window-size=930,760','--window-position=1290,370','--mute-audio','--no-first-run']});
 try{
  const page=await b.newPage({viewport:null});
  page.on('console',m=>{if(m.text().startsWith("LAB "))fs.appendFileSync(root+"/events.log",m.text()+"\n")})
  await page.setContent(chart);await page.waitForTimeout(750)
  fs.writeFileSync(root+'/ready','')
  for(let i=0;i<2400&&!fs.existsSync(root+'/end');i++)await page.waitForTimeout(50)
  console.log("LAB FINAL",await page.locator('#status').innerText())
 }finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1})