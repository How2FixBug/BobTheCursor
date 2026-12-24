(() => {
  "use strict";
  const desktop=document.getElementById("desktop"), bob=document.getElementById("bob");
  let pointer=null,lastSent=0,fullscreenRequested=false,previousState=null,previousDistance=null;
  const panel=document.getElementById("rules-panel"),backdrop=document.getElementById("rules-backdrop");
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
    if(event.target.closest("#rules-panel,#controls"))return;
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

  let workspace=null,compiledRules=[],ruleMemory=new Map(),lastAutoFeedback=0;
  const storageKey="bob-blockly-rules-v1";
  function installBlocks(){
    Blockly.common.defineBlocksWithJsonArray([
      {type:"bob_rule",message0:"when %1 then %2",args0:[
        {type:"input_value",name:"CONDITION",check:"Boolean"},
        {type:"field_dropdown",name:"ACTION",options:[["scold Bob","scold"],["reward Bob","congratulate"]]}
      ],colour:20,tooltip:"Give Bob feedback when this condition becomes true."},
      {type:"bob_moves_closer",message0:"Bob moves closer to the mouse",output:"Boolean",colour:145,tooltip:"True while Bob's distance from the mouse is decreasing."},
      {type:"bob_moves_further",message0:"Bob moves further from the mouse",output:"Boolean",colour:145,tooltip:"True while Bob's distance from the mouse is increasing."},
      {type:"bob_moves_toward",message0:"Bob moves towards the mouse",output:"Boolean",colour:145,tooltip:"True when Bob's movement points generally toward the mouse."},
      {type:"bob_moves_away",message0:"Bob moves away from the mouse",output:"Boolean",colour:145,tooltip:"True when Bob's movement points generally away from the mouse."},
      {type:"bob_metric",message0:"mouse distance / %1",args0:[{type:"field_dropdown",name:"METRIC",options:[["distance","distance"],["distance change","distance_change"],["toward score","toward_score"],["movement speed","speed"]]}],output:"Number",colour:195,tooltip:"A live measurement you can compare with a number."}
    ]);
    const gen=Blockly.JavaScript.javascriptGenerator;
    gen.forBlock.bob_rule=(block,generator)=>{
      const condition=generator.valueToCode(block,"CONDITION",generator.ORDER_NONE)||"false";
      const action=block.getFieldValue("ACTION");
      return "rules.push({id:"+JSON.stringify(block.id)+",action:"+JSON.stringify(action)+",condition:(ctx)=>("+condition+")});\n";
    };
    gen.forBlock.bob_moves_closer=() => ["ctx.distanceChange < -0.00008",gen.ORDER_ATOMIC];
    gen.forBlock.bob_moves_further=() => ["ctx.distanceChange > 0.00008",gen.ORDER_ATOMIC];
    gen.forBlock.bob_moves_toward=() => ["ctx.towardScore > 0.00002",gen.ORDER_ATOMIC];
    gen.forBlock.bob_moves_away=() => ["ctx.towardScore < -0.00002",gen.ORDER_ATOMIC];
    gen.forBlock.bob_metric=(block)=>["ctx."+block.getFieldValue("METRIC"),gen.ORDER_ATOMIC];
  }
  function compileRules(){
    if(!workspace)return;
    try{
      const code=Blockly.JavaScript.javascriptGenerator.workspaceToCode(workspace);
      const rules=[];
      new Function("ctx","rules",code)({},rules);
      compiledRules=rules;
      document.getElementById("rules-status").textContent=rules.length?rules.length+" active rule"+(rules.length===1?"":"s"):"No rules yet";
      localStorage.setItem(storageKey,JSON.stringify(Blockly.serialization.workspaces.save(workspace)));
    }catch(error){
      compiledRules=[];
      document.getElementById("rules-status").textContent="Check the blocks for an incomplete rule";
      console.warn("Bob rules:",error);
    }
  }
  function openRules(){
    panel.hidden=false;backdrop.hidden=false;
    if(!workspace&&window.Blockly){
      installBlocks();
      workspace=Blockly.inject("blockly-workspace",{
        theme:Blockly.Themes.Zelos,
        toolbox:{kind:"categoryToolbox",contents:[
          {kind:"category",name:"Bob rules",categorystyle:"logic_category",contents:[{kind:"block",type:"bob_rule"}]},
          {kind:"category",name:"Mouse behavior",categorystyle:"math_category",contents:[
            {kind:"block",type:"bob_moves_closer"},{kind:"block",type:"bob_moves_further"},
            {kind:"block",type:"bob_moves_toward"},{kind:"block",type:"bob_moves_away"},
            {kind:"block",type:"bob_metric"}]},
          {kind:"category",name:"Logic",categorystyle:"logic_category",contents:[
            {kind:"block",type:"logic_compare"},{kind:"block",type:"logic_operation"},
            {kind:"block",type:"logic_negate"},{kind:"block",type:"logic_boolean"}]},
          {kind:"category",name:"Numbers",categorystyle:"math_category",contents:[
            {kind:"block",type:"math_number"},{kind:"block",type:"math_arithmetic"}]}
        ]},
        trashcan:true,grid:{spacing:20,length:3,colour:"#dce4dd",snap:true},
        zoom:{controls:true,wheel:true,startScale:0.9,maxScale:1.5,minScale:0.45}
      });
      try{
        const saved=localStorage.getItem(storageKey);
        if(saved)Blockly.serialization.workspaces.load(JSON.parse(saved),workspace);
      }catch(error){console.warn("Could not restore Bob rules:",error);}
      workspace.addChangeListener(event=>{
        if(event.isUiEvent)return;
        compileRules();
      });
      compileRules();
      setTimeout(()=>Blockly.svgResize(workspace),0);
    }else if(workspace){setTimeout(()=>Blockly.svgResize(workspace),0);}
  }
  function closeRules(){panel.hidden=true;backdrop.hidden=true;}
  document.getElementById("rules-open").addEventListener("click",openRules);
  document.getElementById("rules-close").addEventListener("click",closeRules);
  document.getElementById("rules-done").addEventListener("click",closeRules);
  backdrop.addEventListener("click",closeRules);
  window.addEventListener("resize",()=>{if(workspace&&!panel.hidden)Blockly.svgResize(workspace);});

  function evaluateRules(state){
    if(!pointer||!compiledRules.length)return;
    const dx=pointer.x-state.x,dy=pointer.y-state.y;
    const distance=Math.hypot(dx,dy);
    let towardScore=0,speed=0;
    if(previousState){
      const vx=state.x-previousState.x,vy=state.y-previousState.y;
      speed=Math.hypot(vx,vy);
      const toMouse=Math.hypot(dx,dy)||1;
      towardScore=(vx*dx+vy*dy)/toMouse;
    }
    const distanceChange=previousDistance===null?0:distance-previousDistance;
    const ctx={distance,distanceChange,towardScore,speed};
    const now=performance.now();
    for(const rule of compiledRules){
      let active=false;
      try{active=Boolean(rule.condition(ctx));}catch(error){console.warn("Rule evaluation:",error);}
      const wasActive=ruleMemory.get(rule.id)||false;
      if(active&&!wasActive&&now-lastAutoFeedback>350){
        lastAutoFeedback=now;
        feedback(rule.action);
      }
      ruleMemory.set(rule.id,active);
    }
    previousDistance=distance;
    previousState={x:state.x,y:state.y};
  }
  async function tick(){
    try{
      if(pointer&&performance.now()-lastSent>35){lastSent=performance.now();await api("/api/player",pointer);}
      const state=await api("/api/state"),r=desktop.getBoundingClientRect();
      bob.style.left=(state.x*r.width)+"px";bob.style.top=(state.y*r.height)+"px";
      evaluateRules(state);
    }catch(error){console.error("Bob connection:",error);}
  }
  setInterval(tick,30);tick();
})();
