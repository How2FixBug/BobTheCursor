(() => {
  "use strict";
  const desktop=document.getElementById("desktop"),bob=document.getElementById("bob");
  const panel=document.getElementById("goals-panel"),backdrop=document.getElementById("goals-backdrop");
  let pointer=null,realPointer=null,lastSent=0,fullscreenRequested=false,previousState=null,previousDistance=null;
  let training=null,trainingFeedbackTimes=new Map(),trainingFeedbackQueue=[],trainingRuleScores=new Map();
  const storageKey="bob-custom-rules-v1";
  const blockInfo={
    closer:{label:"Bob moves closer to mouse",kind:"movement"},
    further:{label:"Bob moves further from mouse",kind:"movement"},
    toward:{label:"Bob moves towards mouse",kind:"movement"},
    away:{label:"Bob moves away from mouse",kind:"movement"},
    distance_gt:{label:"Mouse distance is greater than",kind:"distance",value:0.3},
    distance_lt:{label:"Mouse distance is less than",kind:"distance",value:0.2},
    near:{label:"Mouse is nearby",kind:"distance",value:0.2},
    speed_gt:{label:"Bob speed is greater than",kind:"speed",value:0.001},
    speed_lt:{label:"Bob speed is less than",kind:"speed",value:0.001},
    direct:{label:"Bob's heading points directly at mouse",kind:"efficiency"},
    efficient:{label:"Bob makes progress with less movement",kind:"efficiency"},
    smooth:{label:"Bob avoids unnecessary turns",kind:"efficiency"}
  };
  let rules=[],selectedRule=null,ruleMemory=new Map(),lastAutoFeedback=0,previousMetrics=null;
  async function api(path,body){
    const response=await fetch(path,{method:body===undefined?"GET":"POST",headers:body===undefined?{}:{"Content-Type":"application/json"},body:body===undefined?undefined:JSON.stringify(body)});
    const data=await response.json();if(!response.ok||data.ok===false)throw new Error(data.error||"Request failed");return data;
  }
  function trackPointer(event){
    if(event.target.closest("#goals-panel,#controls"))return;
    const r=desktop.getBoundingClientRect();realPointer={x:(event.clientX-r.left)/r.width,y:(event.clientY-r.top)/r.height};
    if(!training)pointer=realPointer;
  }
  desktop.addEventListener("pointermove",trackPointer);
  desktop.addEventListener("pointerdown",async event=>{
    trackPointer(event);
    if(event.target.closest("#goals-panel,#controls"))return;
    if(!fullscreenRequested&&!document.fullscreenElement){fullscreenRequested=true;try{await desktop.requestFullscreen();}catch(_){}}
  });
  async function feedback(action){try{await api("/api/feedback",{action});}catch(error){console.error("Bob feedback:",error);}}
  document.getElementById("scold").addEventListener("click",()=>feedback("scold"));
  document.getElementById("congratulate").addEventListener("click",()=>feedback("congratulate"));
  document.getElementById("reset").addEventListener("click",async()=>{
    if(!window.confirm("Reset Bob? This replaces his learned brain with a new random one."))return;
    try{await api("/api/reset",{});}catch(error){console.error("Bob reset:",error);}
  });
  const trainPanel=document.getElementById("quick-train-panel"),trainCursor=document.getElementById("training-cursor");
  const trainMode=document.getElementById("train-mode"),trainDuration=document.getElementById("train-duration");
  const trainSpeed=document.getElementById("train-speed"),trainTurn=document.getElementById("train-turn"),trainRadius=document.getElementById("train-radius");
  const turnSetting=document.getElementById("turn-setting"),radiusSetting=document.getElementById("radius-setting");
  const trainStatus=document.getElementById("train-status"),trainFill=document.getElementById("train-progress-fill");
  function updateTrainFields(){turnSetting.hidden=trainMode.value!=="random";radiusSetting.hidden=trainMode.value!=="orbit";}
  trainMode.addEventListener("change",updateTrainFields);updateTrainFields();
  document.getElementById("quick-train-open").addEventListener("click",()=>{trainPanel.hidden=false;});
  document.getElementById("train-close").addEventListener("click",()=>{if(!training)trainPanel.hidden=true;});
  document.getElementById("train-stop").addEventListener("click",stopTraining);
  document.getElementById("train-start").addEventListener("click",startTraining);
  const list=document.getElementById("goals-list"),status=document.getElementById("goals-status");
  function saveRules(){try{localStorage.setItem(storageKey,JSON.stringify(rules));}catch(error){console.warn("Could not save rules:",error);}}
  function esc(value){return String(value).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
  function newRule(){return {id:"r"+Math.random().toString(36).slice(2),conditions:[{id:"c"+Math.random().toString(36).slice(2),type:"closer"}],logic:"AND",action:"scold"};}
  function render(){
    list.innerHTML="";
    if(!selectedRule&&rules.length)selectedRule=rules[0].id;
    if(!rules.length){list.innerHTML='<div class="empty-workspace">No rules yet.<br>Click <b>+ New rule</b> to start building.</div>';status.textContent="No rules yet";return;}
    for(const rule of rules){
      const card=document.createElement("article");card.className="rule-card"+(selectedRule===rule.id?" selected-rule":"");card.dataset.rule=rule.id;
      const top=document.createElement("div");top.className="rule-top";top.innerHTML='<span class="rule-name">RULE '+(rules.indexOf(rule)+1)+'</span><button class="rule-delete" data-delete-rule="'+esc(rule.id)+'" type="button">Delete</button>';card.appendChild(top);
      const stack=document.createElement("div");stack.className="rule-stack";stack.innerHTML='<div class="rule-when">WHEN</div>';
      rule.conditions.forEach((condition,index)=>{
        if(index>0){const logic=document.createElement("div");logic.className="logic-row";logic.innerHTML=' <select data-logic="'+esc(rule.id)+'"><option value="AND" '+(rule.logic==="AND"?"selected":"")+'>AND (all true)</option><option value="OR" '+(rule.logic==="OR"?"selected":"")+'>OR (any true)</option></select>';stack.appendChild(logic);}
        const info=blockInfo[condition.type]||blockInfo.closer;
        const row=document.createElement("div");row.className="condition-row "+info.kind;row.dataset.condition=condition.id;
        let label=esc(info.label);
        if(["distance_gt","distance_lt","near","speed_gt","speed_lt"].includes(condition.type)){
          let operator=condition.type.endsWith("_lt")?"<":">";
          if(condition.type==="near")operator="<";
          row.innerHTML='<span>'+label+'</span> <b>'+operator+'</b> <input type="number" min="0" max="2" step="0.01" value="'+esc(condition.value??info.value)+'" data-value="'+esc(rule.id)+'" data-condition="'+esc(condition.id)+'"> <span>'+(condition.type.startsWith("speed")?"normalized units/tick":"normalized screen distance (0–1)")+'</span><button class="condition-remove" data-remove-condition="'+esc(rule.id)+'" data-id="'+esc(condition.id)+'" aria-label="Remove condition" type="button">×</button>';
        }else{
          row.innerHTML='<span>'+label+'</span><button class="condition-remove" data-remove-condition="'+esc(rule.id)+'" data-id="'+esc(condition.id)+'" aria-label="Remove condition" type="button">×</button>';
        }
        stack.appendChild(row);
      });
      const add=document.createElement("button");add.type="button";add.className="add-condition";add.textContent="+ Add another condition";add.dataset.addTo=rule.id;stack.appendChild(add);
      card.appendChild(stack);
      const action=document.createElement("div");action.className="rule-action";action.innerHTML='<span>THEN</span><select data-action="'+esc(rule.id)+'"><option value="scold" '+(rule.action==="scold"?"selected":"")+'>Scold Bob</option><option value="congratulate" '+(rule.action==="congratulate"?"selected":"")+'>Reward Bob</option></select>';card.appendChild(action);
      list.appendChild(card);
    }
    status.textContent=rules.length+" rule"+(rules.length===1?"":"s")+" active";
  }
  function addCondition(ruleId,type){
    const rule=rules.find(r=>r.id===ruleId);if(!rule)return;
    const item={id:"c"+Math.random().toString(36).slice(2),type};
    if(blockInfo[type].value!==undefined)item.value=blockInfo[type].value;
    rule.conditions.push(item);selectedRule=ruleId;saveRules();render();
  }
  document.getElementById("add-goal").addEventListener("click",()=>{const rule=newRule();rules.push(rule);selectedRule=rule.id;saveRules();render();});
  document.querySelectorAll("[data-add]").forEach(button=>button.addEventListener("click",()=>{
    if(!rules.length){const rule=newRule();rules.push(rule);selectedRule=rule.id;}
    addCondition(selectedRule||rules[0].id,button.dataset.add);
  }));
  list.addEventListener("click",event=>{
    const del=event.target.closest("[data-delete-rule]");
    if(del){rules=rules.filter(r=>r.id!==del.dataset.deleteRule);ruleMemory.delete(del.dataset.deleteRule);saveRules();render();return;}
    const remove=event.target.closest("[data-remove-condition]");
    if(remove){const rule=rules.find(r=>r.id===remove.dataset.removeCondition);if(rule){rule.conditions=rule.conditions.filter(c=>c.id!==remove.dataset.id);if(!rule.conditions.length)rule.conditions.push({id:"c"+Math.random().toString(36).slice(2),type:"closer"});saveRules();render();}return;}
    const add=event.target.closest("[data-add-to]");
    if(add){selectedRule=add.dataset.addTo;document.querySelectorAll("[data-add]").forEach(b=>b.classList.add("palette-highlight"));render();return;}
  });
  list.addEventListener("change",event=>{
    const target=event.target;
    if(target.dataset.logic){const rule=rules.find(r=>r.id===target.dataset.logic);if(rule){rule.logic=target.value;saveRules();}}
    if(target.dataset.action){const rule=rules.find(r=>r.id===target.dataset.action);if(rule){rule.action=target.value;saveRules();}}
    if(target.dataset.value){const rule=rules.find(r=>r.id===target.dataset.value),condition=rule?.conditions.find(c=>c.id===target.dataset.condition);if(condition){condition.value=Number(target.value);saveRules();}}
  });
  list.addEventListener("input",event=>{
    const target=event.target;if(target.dataset.value){const rule=rules.find(r=>r.id===target.dataset.value),condition=rule?.conditions.find(c=>c.id===target.dataset.condition);if(condition){condition.value=Number(target.value);saveRules();}}
  });
  const presetPanel=document.getElementById("presets-panel");
  const customPresetKey="bob-custom-goal-presets-v1";
  const builtinPresets={
    follow:[
      {conditions:["closer","toward"],logic:"AND",action:"congratulate"},
      {conditions:["further","away"],logic:"OR",action:"scold"}
    ],
    "keep-close":[
      {conditions:["distance_lt"],values:[0.2],logic:"AND",action:"congratulate"},
      {conditions:["distance_gt"],values:[0.35],logic:"AND",action:"scold"}
    ],
    avoid:[
      {conditions:["further","away"],logic:"AND",action:"congratulate"},
      {conditions:["closer","toward"],logic:"OR",action:"scold"}
    ],
    move:[
      {conditions:["speed_gt"],values:[0.0005],logic:"AND",action:"congratulate"},
      {conditions:["speed_lt"],values:[0.0002],logic:"AND",action:"scold"}
    ],
    careful:[
      {conditions:["distance_gt"],values:[0.25],logic:"AND",action:"congratulate"},
      {conditions:["distance_lt"],values:[0.08],logic:"AND",action:"scold"}
    ],
    efficient:[
      {conditions:["direct","efficient"],logic:"AND",action:"congratulate"},
      {conditions:["smooth"],logic:"AND",action:"congratulate"}
    ]
  };
  function makePresetGoals(definitions){
    return definitions.map(def=>{
      const rule=newRule();rule.conditions=def.conditions.map((type,i)=>({id:"c"+Math.random().toString(36).slice(2),type,...(def.values&&def.values[i]!==undefined?{value:def.values[i]}:{})}));
      rule.logic=def.logic;rule.action=def.action;return rule;
    });
  }
  function readCustomPresets(){try{const value=JSON.parse(localStorage.getItem(customPresetKey)||"[]");return Array.isArray(value)?value:[];}catch(_){return [];}}
  function refreshCustomPresets(){
    const select=document.getElementById("custom-preset-select"),saved=readCustomPresets(),current=select.value;
    select.innerHTML="";
    if(!saved.length){select.add(new Option("No custom presets saved",""));return;}
    saved.forEach((preset,index)=>select.add(new Option(preset.name,String(index))));
    if(saved.some((p,i)=>String(i)===current))select.value=current;
  }
  document.getElementById("presets-open").addEventListener("click",()=>{
    presetPanel.hidden=!presetPanel.hidden;
    if(!presetPanel.hidden)refreshCustomPresets();
  });
  document.getElementById("apply-preset").addEventListener("click",()=>{
    const name=document.getElementById("builtin-preset").value;
    rules=makePresetGoals(builtinPresets[name]);selectedRule=rules[0]?.id||null;ruleMemory.clear();saveRules();render();
    document.getElementById("preset-status").textContent="Loaded built-in preset.";
  });
  document.getElementById("save-preset").addEventListener("click",()=>{
    const name=document.getElementById("custom-preset-name").value.trim();
    if(!name){document.getElementById("preset-status").textContent="Give your preset a name first.";return;}
    if(!rules.length){document.getElementById("preset-status").textContent="Create at least one goal before saving.";return;}
    const saved=readCustomPresets();saved.push({name,rules:JSON.parse(JSON.stringify(rules))});
    try{localStorage.setItem(customPresetKey,JSON.stringify(saved));refreshCustomPresets();document.getElementById("preset-status").textContent="Saved custom preset: "+name;}
    catch(_){document.getElementById("preset-status").textContent="Couldn't save the preset in this browser.";}
  });
  document.getElementById("load-custom-preset").addEventListener("click",()=>{
    const index=Number(document.getElementById("custom-preset-select").value),preset=readCustomPresets()[index];
    if(!preset)return;
    rules=JSON.parse(JSON.stringify(preset.rules));selectedRule=rules[0]?.id||null;ruleMemory.clear();saveRules();render();
    document.getElementById("preset-status").textContent="Loaded: "+preset.name;
  });
  document.getElementById("delete-custom-preset").addEventListener("click",()=>{
    const index=Number(document.getElementById("custom-preset-select").value),saved=readCustomPresets();
    if(!saved[index])return;
    const removed=saved.splice(index,1)[0];
    localStorage.setItem(customPresetKey,JSON.stringify(saved));refreshCustomPresets();
    document.getElementById("preset-status").textContent="Deleted: "+removed.name;
  });
  function openGoals(){panel.hidden=false;backdrop.hidden=false;render();}
  function closeGoals(){panel.hidden=true;backdrop.hidden=true;if(!training)trainPanel.hidden=true;}
  function closeRules(){closeGoals();}
  document.getElementById("goals-open").addEventListener("click",openGoals);
  document.getElementById("goals-close").addEventListener("click",closeGoals);
  document.getElementById("goals-done").addEventListener("click",closeRules);
  backdrop.addEventListener("click",closeRules);
  try{const saved=JSON.parse(localStorage.getItem(storageKey)||"[]");if(Array.isArray(saved))rules=saved.filter(r=>r&&Array.isArray(r.conditions));}catch(error){console.warn("Could not restore rules:",error);}
  function evaluateRules(state, observedPointer=pointer, simulatedStep=null){
    if(!observedPointer||!rules.length)return 0;
    const dx=observedPointer.x-state.x,dy=observedPointer.y-state.y,distance=Math.hypot(dx,dy);
    let towardScore=0,speed=0;
    if(previousState){const vx=state.x-previousState.x,vy=state.y-previousState.y;speed=Math.hypot(vx,vy);const d=Math.hypot(dx,dy)||1;towardScore=(vx*dx+vy*dy)/d;}
    const distanceChange=previousDistance===null?0:distance-previousDistance;
    const moveX=previousState?state.x-previousState.x:0;
    const moveY=previousState?state.y-previousState.y:0;
    const moveDistance=Math.hypot(moveX,moveY);
    const alignment=moveDistance>1e-9&&distance>1e-9
      ?(moveX*dx+moveY*dy)/(moveDistance*distance):0;
    const progressPerMove=moveDistance>1e-9&&previousDistance!==null
      ?(previousDistance-distance)/moveDistance:0;
    const efficiency=Math.max(-1,Math.min(1,0.65*alignment+0.35*progressPerMove));
    const previousMove=previousMetrics||{};
    const previousMoveLength=Math.hypot(previousMove.moveX||0,previousMove.moveY||0);
    const smoothness=moveDistance>1e-9&&previousMoveLength>1e-9
      ?((moveX*(previousMove.moveX||0)+moveY*(previousMove.moveY||0))/(moveDistance*previousMoveLength)):0;
    const metrics={distance,distanceChange,towardScore,speed,alignment,efficiency,smoothness,moveX,moveY};
    const check=condition=>{
      switch(condition.type){
        case "closer":return distanceChange < -0.00008;
        case "further":return distanceChange > 0.00008;
        case "toward":return towardScore > 0.00002;
        case "away":return towardScore < -0.00002;
        case "distance_gt":return distance>Number(condition.value||0);
        case "distance_lt":case "near":return distance<Number(condition.value||0);
        case "speed_gt":return speed>Number(condition.value||0);
        case "speed_lt":return speed<Number(condition.value||0);
        case "direct":return metrics.alignment>0.75;
        case "efficient":return metrics.efficiency>0.65;
        case "smooth":return metrics.smoothness>0.75;
        default:return false;
      }
    };
    const now=performance.now();
    let shapedReward=0;
    const conditionScore=condition=>{
      const value=Number(condition.value||0);
      switch(condition.type){
        case "closer":return Math.max(-1,Math.min(1,-distanceChange/0.001));
        case "further":return Math.max(-1,Math.min(1,distanceChange/0.001));
        case "toward":return Math.max(-1,Math.min(1,towardScore/0.001));
        case "away":return Math.max(-1,Math.min(1,-towardScore/0.001));
        case "distance_gt":return Math.max(-1,Math.min(1,(distance-value)/0.2));
        case "distance_lt":case "near":return Math.max(-1,Math.min(1,(value-distance)/0.2));
        case "speed_gt":return Math.max(-1,Math.min(1,(speed-value)/0.002));
        case "speed_lt":return Math.max(-1,Math.min(1,(value-speed)/0.002));
        case "direct":return Math.max(-1,Math.min(1,alignment));
        case "efficient":return efficiency;
        case "smooth":return Math.max(-1,Math.min(1,smoothness));
        default:return 0;
      }
    };
    for(const rule of rules){
      const values=rule.conditions.map(check);
      const active=values.length>0&&(rule.logic==="OR"?values.some(Boolean):values.every(Boolean));
      const scores=rule.conditions.map(conditionScore);
      let goalScore=rule.logic==="OR"?Math.max(...scores):Math.min(...scores);
      if(rule.action==="scold")goalScore=-goalScore;
      const oldScore=trainingRuleScores.get(rule.id)||0;
      if(training&&simulatedStep!==null){shapedReward+=0.42*(goalScore-oldScore)+0.10*goalScore;trainingRuleScores.set(rule.id,goalScore);}
      const wasActive=ruleMemory.get(rule.id)||false;
      if(!training&&active&&!wasActive&&now-lastAutoFeedback>350){lastAutoFeedback=now;feedback(rule.action);}
      ruleMemory.set(rule.id,active);
    }
    previousDistance=distance;previousState={x:state.x,y:state.y};previousMetrics=metrics;
    return Math.max(-1,Math.min(1,shapedReward));
  }
  function startTraining(){
    if(training)return;
    const duration=Math.max(5,Math.min(3600,Number(trainDuration.value)||30));
    const origin=realPointer||{x:0.5,y:0.5},now=performance.now();
    training={mode:trainMode.value,speed:Math.max(0.02,Math.min(1.5,Number(trainSpeed.value)||0.35)),
      turnEvery:Math.max(0.2,Math.min(10,Number(trainTurn.value)||1.5)),
      radius:Math.max(0.05,Math.min(0.8,Number(trainRadius.value)||0.2)),
      x:origin.x,y:origin.y,angle:Math.random()*Math.PI*2,started:now,
      totalSteps:duration*60,completedSteps:0,stepCount:0,busy:false,pendingRewards:[],pendingRewardStartStep:0};
    trainingFeedbackTimes.clear();trainingFeedbackQueue=[];trainingRuleScores.clear();ruleMemory.clear();previousDistance=null;previousState=null;
    trainCursor.hidden=false;
    document.getElementById("train-start").disabled=true;document.getElementById("train-stop").disabled=false;
    trainStatus.textContent="Fast training started… simulation is being batch-processed.";
    trainPanel.hidden=false;
  }
  function stopTraining(completed=false){
    if(!training)return;
    const finished=training;
    training=null;trainCursor.hidden=true;pointer=realPointer;
    document.getElementById("train-start").disabled=false;document.getElementById("train-stop").disabled=true;
    trainFill.style.width=completed?"100%":"0%";
    // Always release the simulation thread, even if this run made no reward samples.
    api("/api/train-reward",{rewards:finished?.pendingRewards||[],start_step:finished?.pendingRewardStartStep||0})
      .catch(error=>console.error("Final reward batch:",error));
    trainStatus.textContent=completed?"Training complete. Bob's updated brain is saved.":"Training stopped. Bob's updated brain is saved.";
  }
  async function updateTrainingBatch(){
    if(!training||training.busy)return;
    const t=training;
    t.busy=true;
    try{
      const steps=Math.min(240,t.totalSteps-t.completedSteps);
      if(steps<=0){stopTraining(true);return;}
      const result=await api("/api/train-batch",{
        steps,mode:t.mode,x:t.x,y:t.y,speed:t.speed,turn_every:t.turnEvery,
        radius:t.radius,angle:t.angle,step_count:t.stepCount,
        rewards:t.pendingRewards,reward_start_step:t.pendingRewardStartStep
      });
      t.x=result.x;t.y=result.y;t.angle=result.angle;t.stepCount=result.step_count;
      t.completedSteps+=steps;
      t.pendingRewards=[];
      t.pendingRewardStartStep=result.batch_start_step;
      trainingFeedbackQueue=[];
      for(let index=0;index<result.samples.length;index++){
        const sample=result.samples[index];
        const player={x:sample.player_x,y:sample.player_y};
        pointer=player;
        t.pendingRewards.push(evaluateRules({x:sample.x,y:sample.y},player,t.completedSteps-steps+index+1));
      }
      if(trainingFeedbackQueue.length)await feedback(trainingFeedbackQueue.shift());
      const rect=desktop.getBoundingClientRect();
      trainCursor.style.left=(t.x*rect.width)+"px";trainCursor.style.top=(t.y*rect.height)+"px";
      if(result.state){
        bob.style.left=(result.state.x*rect.width)+"px";
        bob.style.top=(result.state.y*rect.height)+"px";
      }
      const progress=Math.min(1,t.completedSteps/t.totalSteps);
      trainFill.style.width=(progress*100)+"%";
      const simulatedSeconds=(t.completedSteps/60).toFixed(1);
      trainStatus.textContent="Fast training… "+simulatedSeconds+" / "+(t.totalSteps/60)+" simulated seconds ("+Math.round(progress*100)+"%)";
      if(t.completedSteps>=t.totalSteps)stopTraining(true);
    }catch(error){
      console.error("Quick Train batch:",error);
      trainStatus.textContent="Training paused: "+error.message;
      stopTraining(false);
    }finally{
      if(training===t)t.busy=false;
    }
  }
  let tickRunning=false;
  async function tick(){
    if(tickRunning)return;
    tickRunning=true;
    try{
      if(training)await updateTrainingBatch();
      else if(pointer&&performance.now()-lastSent>35){lastSent=performance.now();await api("/api/player",pointer);}
      if(!training){
        const state=await api("/api/state"),r=desktop.getBoundingClientRect();
        bob.style.left=(state.x*r.width)+"px";bob.style.top=(state.y*r.height)+"px";
        evaluateRules(state);
      }
    }catch(error){console.error("Bob connection:",error);}
    finally{tickRunning=false;}
  }
  setInterval(tick,30);tick();
})();