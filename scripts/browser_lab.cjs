const { chromium }=require("playwright");
const fs=require("node:fs");
(async()=>{
 const root=process.argv[2];
 const br=await chromium.launch({headless:false,channel:"chrome",args:['--window-size=900,640','--window-position=1300,320','--no-first-run','--no-default-browser-check','--mute-audio']});
 try{
  const page=await br.newPage({viewport:null});
  page.on("console",entry=>{if(entry.text().startsWith("LAB ")) console.log(entry.text())});
  await page.setContent('<title>Orbit lab 08</title><body style="padding:44px;font:26px Segoe UI"><h2>Local test</h2><a href="#video" onclick="console.log(\'LAB YouTube\'); setTimeout(()=>{document.title=\'YouTube · Orbit lab 08\';this.remove();document.getElementById(\'out\').innerText=\'YouTube\'},420)">YouTube</a> <button onclick="console.log(\'LAB Help\')">Help</button><p id="out"></p><input placeholder="Search" aria-label="Search"><label>Pass <input type="password" aria-label="ProtectedText" value="never-read"></label></body>');
  if (process.argv[3] === 'failed' || process.argv[3] === 'late') {
   await page.evaluate(late => {
    const link = document.querySelector('a');
    link.onclick = ev => {
     ev.preventDefault();
     console.log("LAB YouTube");
     document.title = "Loading https://www.youtube.com/";
     document.body.innerText = "Loading…";
     setTimeout(() => {
      document.title = late ? "YouTube" : "www.youtube.com";
      document.body.innerText = late ? "Home" : "This site can’t be reached";
      console.log(late ? "LAB rendered" : "LAB failed");
     }, late ? 3950 : 1100);
    };
   }, process.argv[3] === 'late');
  }
  await page.waitForTimeout(1100); console.log("LAB ready",await page.title());
  fs.writeFileSync(root+'/ready','');
  for(let i=0;i<1800&&!fs.existsSync(root+'/end');i++)await page.waitForTimeout(50);
  console.log('LAB FINAL',await page.title());
 }finally{await br.close()}
})().catch(e=>{console.log("LAB ERROR",e.message.slice(0,120));process.exitCode=1})