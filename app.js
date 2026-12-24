(() => {
  "use strict";
  const desktop=document.getElementById("desktop"), bob=document.getElementById("bob");
  let pointer=null,lastSent=0,fullscreenRequested=false;
  async function api(path,body){
    const response=await fetch(path,{method:body===undefined?"GET":"POST",headers:body===undefined?{}:{"Content-Type":"application/json"},body:body===undefined?undefined:JSON.stringify(body)});
    const data=await response.json();
    if(!response.ok||data.ok===false)throw new Error(data.error||"Request failed");
    return data;
  }
  function trackPointer(event){
    const r=desktop.getBoundingClientRect();
    pointer={x:(event.clientX-r.left)/r.width,y:(event.clientY-r.top)/r.height};
  }
  desktop.addEventListener("pointermove",trackPointer);
  desktop.addEventListener("pointerdown",async event=>{
    trackPointer(event);
    if(!fullscreenRequested&&!document.fullscreenElement){
      fullscreenRequested=true;
      try{await desktop.requestFullscreen();}catch(_){}
    }
  });
  async function feedback(action){try{await api("/api/feedback",{action});}catch(error){console.error("Bob feedback:",error);}}
  document.getElementById("scold").addEventListener("click",()=>feedback("scold"));
  document.getElementById("congratulate").addEventListener("click",()=>feedback("congratulate"));
  document.getElementById("reset").addEventListener("click",async()=>{
    if(!window.confirm("Reset Bob? This replaces his learned brain with a new random one."))return;
    try{await api("/api/reset",{});}catch(error){console.error("Bob reset:",error);}
  });
  async function tick(){
    try{
      if(pointer&&performance.now()-lastSent>35){lastSent=performance.now();await api("/api/player",pointer);}
      const state=await api("/api/state"),r=desktop.getBoundingClientRect();
      bob.style.left=(state.x*r.width)+"px";bob.style.top=(state.y*r.height)+"px";
    }catch(error){console.error("Bob connection:",error);}
  }
  setInterval(tick,30);tick();
})();
