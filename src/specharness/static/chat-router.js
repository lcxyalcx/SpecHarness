(() => {
  "use strict";
  const { t } = window.SpecI18n;

  const lanes = [
    {id:"weak", label:t("Small model", "小模型直出"), face:"DIRECT", color:"#b9481d", pale:"#ffce8b",
      info:t("The small model handles routine work like reading files.", "读取文件等简单操作，可以直接交给小模型。"),
      socket:[112,108], route:"M272 147 237 164H210L153 135H133L112 124",
      point:-151, glyph:"M2 -9 -7 1h5l-1 8 10-12H1z"},
    {id:"review", label:t("Review", "大模型审核"), face:"VERIFY", color:"#12775f", pale:"#9de8cd",
      info:t("The small model drafts a response. The large model checks selected parts and fixes errors.", "小模型先起草，大模型复核选中的片段，只修改有问题的地方。"),
      socket:[535,56], route:"M374 136 407 117H437L485 89H508L535 74",
      point:-35, glyph:"M-6 -5h10v9H-6z M-1 -8h9v8"},
    {id:"strong", label:t("Takeover", "大模型接手"), face:"EXPERT", color:"#7651a0", pale:"#e1c7ff",
      info:t("The large model can start complex tasks, handle risky steps or take over after repeated tool failures.", "大模型可以处理复杂任务的首步、高风险操作，也能在工具连续出错后接手。"),
      socket:[540,165], route:"M389 158 414 172H438L471 191H509L540 181",
      point:33, glyph:"m0 -8 8 4v8l-8 4-8-4v-8z M-8 -4 0 0l8-4 M0 0v8"}
  ];
  const centre = {x:322, y:98};
  const one = n => Math.round(n*10)/10;
  let serial = 0;

  function ellipse(x,y,rx,ry,fill,extra="") {
    return '<ellipse cx="'+x+'" cy="'+y+'" rx="'+rx+'" ry="'+ry+'" fill="'+fill+'" '+extra+'/>';
  }
  function path(d,stroke,width,rest="") {
    return '<path d="'+d+'" stroke="'+stroke+'" stroke-width="'+width+'" fill="none" '+rest+'/>';
  }
  function bolt(x,y,size=1) {
    return '<g transform="translate('+x+' '+y+') scale('+size+')">'+
      ellipse(0,0,3,1.65,"#b3ad9d",'stroke="#6b6c63" stroke-width=".8"')+
      path("M-1.65 .7 1.5 -.65","#56574f",.8)+'</g>';
  }
  function defs() {
    return '<defs>'+
      lanes.map(lane=>'<radialGradient id="@glow-'+lane.id+'"><stop stop-color="'+lane.color+'" stop-opacity=".7"/><stop offset=".5" stop-color="'+lane.pale+'" stop-opacity=".8"/><stop offset="1" stop-color="'+lane.pale+'" stop-opacity="0"/></radialGradient>').join("")+
      '<linearGradient id="@lid" x2="72%" y2="100%"><stop stop-color="#fffdf2"/><stop offset=".48" stop-color="#f1ebdb"/><stop offset=".87" stop-color="#ddd3bd"/><stop offset="1" stop-color="#c7bca6"/></linearGradient>'+
      '<linearGradient id="@body"><stop stop-color="#746f62"/><stop offset=".15" stop-color="#c9c2ae"/><stop offset=".39" stop-color="#8e8978"/><stop offset=".6" stop-color="#aca799"/><stop offset=".83" stop-color="#64655b"/><stop offset="1" stop-color="#a8a899"/></linearGradient>'+
      '<linearGradient id="@copper"><stop stop-color="#82553e"/><stop offset=".12" stop-color="#c49269"/><stop offset=".34" stop-color="#e7bd8d"/><stop offset=".52" stop-color="#a86c45"/><stop offset=".76" stop-color="#c38e69"/><stop offset="1" stop-color="#80543f"/></linearGradient>'+
      '<linearGradient id="@dark"><stop stop-color="#57594f"/><stop offset=".37" stop-color="#858579"/><stop offset=".6" stop-color="#51544b"/><stop offset="1" stop-color="#73766b"/></linearGradient>'+
      '<linearGradient id="@rim" x2="60%" y2="100%"><stop stop-color="#faf7e8"/><stop offset=".37" stop-color="#b7ae97"/><stop offset=".66" stop-color="#dbd2bb"/><stop offset="1" stop-color="#a19880"/></linearGradient>'+
      '<radialGradient id="@aura"><stop stop-color="#d8af76" stop-opacity=".55"/><stop offset=".6" stop-color="#e5d7bd" stop-opacity=".29"/><stop offset="1" stop-color="#f8f1e2" stop-opacity="0"/></radialGradient>'+
      '<radialGradient id="@fade"><stop offset=".2" stop-color="white"/><stop offset=".7" stop-color="white" stop-opacity=".7"/><stop offset="1" stop-color="white" stop-opacity="0"/></radialGradient>'+
      '<pattern id="@mesh" width="17" height="9.6" patternUnits="userSpaceOnUse"><path d="m0 0 17 9.6M17 0 0 9.6" fill="none" stroke="#b7ad97" stroke-opacity=".39" stroke-width=".45"/><circle cx="8.5" cy="4.8" r=".65" fill="#a2967e" opacity=".53"/></pattern>'+
      '<mask id="@field"><ellipse cx="319" cy="122" rx="326" ry="113" fill="url(#@fade)"/></mask>'+
      '<filter id="@soft" x="-40%" y="-80%" width="180%" height="260%"><feGaussianBlur stdDeviation="4.2"/></filter>'+
      '</defs>';
  }
  function field() {
    const ghost=[
      "M-6 147h43l45-25h23", "M13 159h40l34-19h19","M44 67h36l30 17h62l24 14h30",
      "M159 198h37l37-21h25","M164 200h35l36-20h24",
      "M397 51h22l37-20h67", "M411 54h18l31-17h43",
      "M433 137h16l29 16h64l14-7h38","M560 99h15l30-16h41",
      "M564 104h16l30-16h27","M556 200h27l32 17h42"
    ].map(d=>path(d,"#af9e83",.85)).join("");
    const vias=[[226,98],[258,177],[282,62],[418,51],[449,137],[542,153],[156,182],[202,84],[388,73],[458,188]]
      .map(([x,y])=>ellipse(x,y,2.2,1.4,"#fff9ea",'stroke="#aa9470" stroke-width=".85"')).join("");
    return '<g class="ri-ground" pointer-events="none">'+ellipse(325,132,291,98,"url(#@aura)")+
      '<g mask="url(#@field)"><path d="M0 12h650v220H0z" fill="url(#@mesh)"/>'+ghost+vias+
      ellipse(322,149,128,62,"none",'stroke="#b7ac93" stroke-width=".75" stroke-dasharray="1 4"')+
      ellipse(322,149,118,57,"none",'stroke="#b7ac93" stroke-width=".65" stroke-dasharray="40 6 3 6"')+'</g></g>';
  }
  function orbit() {
    // Rotate inside a flattened plane so the light follows the dial's perspective.
    const arcs=lanes.map((lane,i)=>'<g transform="rotate('+(120*i)+')">'+
      path("M-125 0A125 125 0 0 1-62.5 -108.25",lane.color,1.2,'opacity=".54"')+
      '<circle cx="-62.5" cy="-108.25" r="8" fill="'+lane.color+'" opacity=".15"/>'+
      '<circle cx="-62.5" cy="-108.25" r="4" fill="'+lane.color+'" stroke="#fffefa" stroke-width="1.4"/></g>').join("");
    return '<g transform="translate(322 109) scale(1 .44)" class="ri-orbit" pointer-events="none">'+
      '<circle r="125" fill="none" stroke="#af8963" stroke-opacity=".38" stroke-width=".85" stroke-dasharray="2 6"/>'+
      '<g class="ri-orbit-track">'+arcs+'</g></g>';
  }
  function traces(lane) {
    // All layers share a phase and a 68-unit cycle on a normalised 100-unit path.
    const pulse=(stroke,width,dash,opacity=1)=>path(lane.route,stroke,width,
      'pathLength="100" stroke-dasharray="'+dash+'" opacity="'+opacity+'"');
    return '<g class="ri-wire" data-line="'+lane.id+'" stroke-linejoin="round" stroke-linecap="round">'+
      path(lane.route,"transparent",18)+
      path(lane.route,lane.color,10,'class="ri-channel"')+
      [-4.2,4.2].map(offset=>path(lane.route,"#b8aa90",.85,'transform="translate(0 '+offset+')"')).join("")+
      path(lane.route,lane.color,1.9)+
      '<g class="ri-pulse" pointer-events="none">'+
      pulse(lane.color,4.5,"0 53 15 0",.38)+pulse(lane.pale,1.9,"0 59 9 0")+
      pulse(lane.color,14,"0 68",.12)+pulse(lane.color,7,"0 68")+
      pulse("#fffef4",3.6,"0 68")+'</g></g>';
  }
  function band(cx,cy,rx,ry,h,fill,edge="#676650") {
    const d='M'+(cx-rx)+' '+cy+'a'+rx+' '+ry+' 0 0 0 '+(2*rx)+' 0v'+h+'a'+rx+' '+ry+' 0 0 1 '+(-2*rx)+' 0z';
    return '<path d="'+d+'" fill="'+fill+'" stroke="'+edge+'" stroke-width=".8"/>';
  }
  function socket(lane) {
    const [x,y]=lane.socket, outline=lane.color;
    const fin=[-14,-9,-4,2,7,12].map(a=>path('M'+(x+a)+' '+(y+16)+'v3',outline,.85)).join("");
    return '<g class="ri-port" data-inspect="'+lane.id+'">'+
      ellipse(x,y+4,87,48,'url(#@glow-'+lane.id+')','class="ri-aura" pointer-events="none"')+
      ellipse(x+3,y+19,29,9,"#695037",'opacity=".25" filter="url(#@soft)"')+
      ellipse(x,y+9,34,17,"none",'class="ri-port-halo" stroke="'+outline+'" stroke-width="1.05" stroke-dasharray="2.5 3.5"')+
      ellipse(x,y+8,35,17,"none",'class="ri-ping" stroke="'+outline+'" stroke-width="1.5" pointer-events="none"')+
      band(x,y+10,28,11,5,"url(#@rim)")+
      ellipse(x,y+10,28,11,"#dfdac8",'stroke="#827d6b" stroke-width=".85"')+fin+
      band(x,y+6,24,10,4,"url(#@dark)")+
      ellipse(x,y+6,24,10,"#cbc7b8",'stroke="#77766a" stroke-width=".8"')+
      ellipse(x,y+5,23,10,lane.pale)+
      '<g class="ri-pad">'+band(x,y+1,23,10,4,outline)+
      ellipse(x,y+1,23,10,lane.pale,'stroke="'+outline+'" stroke-width=".95"')+
      ellipse(x,y,18.2,7.5,"#faf6e9",'stroke="'+outline+'" stroke-width=".6"')+
      '<g transform="translate('+x+' '+y+') scale(.88 .54)">'+
      '<path d="'+lane.glyph+'" fill="'+(lane.id==="weak"?outline:"none")+'" stroke="'+outline+'" stroke-linejoin="round" stroke-width="1.6"/></g></g>'+
      '<rect x="'+(x-35)+'" y="'+(y-21)+'" width="70" height="49" fill="transparent"/></g>';
  }
  function packageBase() {
    const cx=centre.x;
    const foot='<path d="m216 147 97-46q9-4 18 0l97 46q7 3 0 7l-98 48q-8 4-16 0l-98-48q-6-3 0-7z" fill="#e0dbcc" stroke="#9e9786" stroke-width=".85"/>'+
      '<path d="m218 148 96-45q8-4 16 0l95 45q6 3 0 6l-96 46q-7 3-14 0l-97-46q-6-3 0-6z" fill="#e9e5d7" stroke="#bcb29e" stroke-width=".7"/>';
    let pins="";
    for (const side of [-1,1]) {
      for (let i=0;i<18;i++) {
        const x=cx+side*(8+i*4.9),y=185-(8+i*4.9)*.47;
        const d='M'+one(x)+' '+one(y)+'l'+(side*6)+' 3v2.6l'+(side*6)+' 2.8';
        pins+=path(d,"#8d816b",2.2,'stroke-linejoin="round"')+path(d,"#eee0c5",.75,'transform="translate(0 -.6)"');
      }
    }
    const base='<path d="m230 143 87-41 90 41v8l-83 43h-6l-88-43z" fill="url(#@body)" stroke="#6d6c5c" stroke-width=".9"/>'+
      '<path d="m230 143 88-42h6l84 42-84 42h-6z" fill="#a8a99a" stroke="#78796a" stroke-width="1"/>'+
      '<path d="m237 145 81 38h6l76-38" stroke="#e7dfcb" fill="none" stroke-width="1.15"/>';
    return ellipse(cx+4,158,112,39,"#56442a",'opacity=".27" filter="url(#@soft)"')+foot+pins+base;
  }
  function marks() {
    let lines="";
    for(let angle=0;angle<360;angle+=5) {
      const a=angle*Math.PI/180,major=angle%30===0;
      const x1=Math.cos(a)*(major?55:58),y1=Math.sin(a)*(major?55:58);
      lines+=path('M'+one(x1)+' '+one(y1)+' '+one(Math.cos(a)*62)+' '+one(Math.sin(a)*62),major?"#595c53":"#868373",major?1.25:.8);
    }
    return lines;
  }
  function router() {
    const x=centre.x,y=centre.y;
    let layers="";
    for(const [cy,rx,ry,depth,face] of [[144,82,34,6,"@dark"],[137,83,34,5,"@body"],[130,83,34,5,"@dark"],[124,79,32,7,"@copper"],[117,75,30,5,"@body"]]){
      layers+=band(x,cy,rx,ry,depth,'url(#'+face+')')+ellipse(x,cy,rx,ry,"#c3beaa",'stroke="#757364" stroke-width=".9"');
    }
    // A knurled copper spacer sits between the two lower heat spreaders.
    let knurl="";
    for(let a=9;a<174;a+=4.5) {
      const rad=a*Math.PI/180, px=one(x+79*Math.cos(rad)), py=one(124+32*Math.sin(rad)+1.5);
      knurl+=path('M'+px+' '+py+'l-1.05 3.2',"#815a41",.7);
    }
    layers+=knurl;
    const bezel=path("M245 108a77 34 0 0 0 154 0","#484237",5)+
      path("M245 108a77 34 0 0 0 154 0","var(--ri-active-color,#aa502b)",3.4)+
      path("M245 108a77 34 0 0 0 154 0","#fff5c9",1.65,'class="ri-lamp" pathLength="100" stroke-linecap="round"');
    const dial=band(x,y,77,34,10,"url(#@body)")+
      ellipse(x,y,77,34,"url(#@rim)",'stroke="#746e5f" stroke-width="1.2"')+
      ellipse(x,y-.8,74,31.7,"#ebe6d5",'stroke="#fffaf0" stroke-width="1.1"')+
      ellipse(x,y,68,28.8,"#a69d85",'stroke="#9c937e" stroke-width=".75"')+
      '<g transform="translate('+x+' '+y+') scale(1 .428)">'+
      '<circle r="65" fill="#ede8d6" stroke="#736d5e" stroke-width="1.2"/>'+
      marks()+
      '<g fill="none" stroke-width="3.1">'+
      '<path d="M-48 0a48 48 0 0 1 33-45.6" stroke="'+lanes[0].color+'"/>'+
      '<path d="M-5-47.7A48 48 0 0 1 40.2-26.2" stroke="'+lanes[1].color+'"/>'+
      '<path d="M45-16.8A48 48 0 0 1 35.5 32.3" stroke="'+lanes[2].color+'"/></g>'+
      '<g class="ri-scan"><path d="M-2 -52.2A52.2 52.2 0 0 1 14.5-50.1" fill="none" stroke="#b9845d" stroke-width="1.9"/><circle cx="14.5" cy="-50.1" r="1.8" fill="#74533d"/></g>'+
      '<g class="ri-selector"><path d="m48-3.5 10 3.5-10 3.5z" fill="#704e36" stroke="#fff8df" stroke-width="1"/></g></g>'+
      band(x,y-3,41,17.3,4,"url(#@copper)")+
      ellipse(x,y-4,41,17.3,"url(#@lid)",'stroke="#9b896d" stroke-width=".9"')+
      ellipse(x,y-4,37.5,15.5,"none",'stroke="#fffaf0" stroke-width=".8"')+
      '<use href="/static/mark.svg#s-routes" transform="matrix(.57 -.16 .32 .27 '+(x-28)+' '+(y-7)+')"/>'+
      [(-68),68].map(dx=>bolt(x+dx,y, .8)).join("")+
      bolt(x,y+30,.65)+bolt(x,y-30,.65);
    const hardware=[[-65,130],[68,130],[-38,166],[38,166]].map(([dx,cy])=>bolt(x+dx,cy,.8)).join("");
    const pips=lanes.map((lane,i)=>{
      const dx=-14+i*13, cy=124+32*Math.sqrt(1-(dx/79)**2)+3;
      return '<rect x="'+(x+dx-3.5)+'" y="'+one(cy)+'" width="7" height="2.4" rx="1.2" fill="'+lane.color+'" stroke="#73634c" stroke-width=".6"/>';
    }).join("");
    return '<g>'+packageBase()+layers+pips+bezel+'<g class="ri-crown">'+dial+'</g>'+hardware+'</g>';
  }
  function branch(lane) {
    return '<g class="ri-branch" data-branch="'+lane.id+'">'+traces(lane)+socket(lane)+'</g>';
  }
  function scene() {
    return '<svg class="ri-scene" viewBox="0 12 650 211" preserveAspectRatio="xMidYMid meet" aria-hidden="true" focusable="false">'+defs()+field()+orbit()+
      lanes.map(branch).join("")+router()+'</svg>';
  }
  function button(lane) {
    return '<button type="button" class="ri-choice ri-'+lane.id+'" data-lane="'+lane.id+'" aria-pressed="false" style="--ri-line:'+lane.color+'"><span class="ri-route-label"><span class="ri-status-mark" aria-hidden="true"></span>'+lane.label+'</span><span class="ri-eng" aria-hidden="true">'+lane.face+'</span></button>';
  }

  class ChatRouteInstrument extends HTMLElement {
    static get observedAttributes() { return ["hidden","overview"]; }
    attributeChangedCallback(name){
      if(name==="hidden")this.syncMotion();
      else if(this.querySelector(".ri-frame"))this.configureMode();
    }
    connectedCallback() {
      if(!this.hasChildNodes()){
        const id="ri-"+(++serial)+"-";
        const art=scene().replaceAll("@",id);
        this.innerHTML='<div class="ri-frame" role="group">'+art+'<div class="ri-choices">'+lanes.map(button).join("")+'</div></div><div class="ri-readout" aria-live="polite" aria-atomic="true"></div>';
      }
      this.configureMode();
      this.life?.abort();
      this.life=new AbortController();
      const options={signal:this.life.signal};
      this.addEventListener("click",event=>{
        const target=event.target.closest("[data-lane],[data-branch]");
        if(target)this.activate(target.dataset.lane || target.dataset.branch);
      },options);
      this.addEventListener("keydown",event=>{
        const target=event.target.closest("button[data-lane]");
        if(!target)return;
        const i=lanes.findIndex(lane=>lane.id===target.dataset.lane);
        let n;
        if(event.key==="ArrowRight" || event.key==="ArrowDown")n=(i+1)%lanes.length;
        else if(event.key==="ArrowLeft" || event.key==="ArrowUp")n=(i+lanes.length-1)%lanes.length;
        else if(event.key==="Home")n=0;
        else if(event.key==="End")n=lanes.length-1;
        else if(event.key==="Escape"){this.activate("");return;}
        else return;
        event.preventDefault();
        this.querySelector('[data-lane="'+lanes[n].id+'"]').focus();
        this.activate(lanes[n].id,false);
      },options);
      this.motion=matchMedia("(prefers-reduced-motion: reduce)");
      const frame=this.querySelector(".ri-frame");
      frame.addEventListener("pointermove",event=>{
        if(event.pointerType!=="mouse" || !this.hasAttribute("data-moving"))return;
        const bounds=frame.getBoundingClientRect();
        const x=(event.clientX-bounds.left)/bounds.width-.5;
        const y=(event.clientY-bounds.top)/bounds.height-.5;
        frame.style.setProperty("--tilt-x",(-y*8).toFixed(1)+"deg");
        frame.style.setProperty("--tilt-y",(x*10).toFixed(1)+"deg");
        frame.style.setProperty("--shift",(x*-18).toFixed(1)+"px");
      },options);
      frame.addEventListener("pointerleave",()=>{
        for(const p of ["--tilt-x","--tilt-y","--shift"])frame.style.removeProperty(p);
      },options);
      this.motion.addEventListener("change",()=>this.syncMotion(),options);
      document.addEventListener("visibilitychange",()=>this.syncMotion(),options);
      this.observer?.disconnect();
      this.inView=false;
      this.observer=new IntersectionObserver(entries=>{
        this.inView=entries.some(e=>e.isIntersecting && e.intersectionRatio>0);
        this.syncMotion();
      });
      this.observer.observe(this);
      this.syncMotion();
    }
    disconnectedCallback() {
      this.life?.abort();
      this.observer?.disconnect();
      this.removeAttribute("data-moving");
    }
    syncMotion(){
      this.toggleAttribute("data-moving",this.isConnected && this.inView && !this.hidden && !document.hidden && !this.motion?.matches);
    }
    configureMode(){
      const overview=this.hasAttribute("overview");
      this.querySelector(".ri-frame").setAttribute("aria-label",overview?t("Filter activity by route", "按模型分工筛选调度数据"):t("Select a route to see how the models work together", "选择一条路径，了解模型如何分工"));
      const readout=this.querySelector(".ri-readout");
      if(overview)readout?.remove();
      else if(!readout){
        const output=document.createElement("div");
        output.className="ri-readout";
        output.setAttribute("aria-live","polite");
        output.setAttribute("aria-atomic","true");
        this.append(output);
      }
      if(this.dataset.selected)this.choose(this.dataset.selected,false);
      else this.updateDistribution();
      if(!overview){
        this.querySelectorAll("button[data-lane]").forEach((button,index)=>{
          button.removeAttribute("aria-label");
          button.querySelector(".ri-eng").textContent=lanes[index].face;
        });
      }
    }
    setDistribution(values){
      this.distribution=values;
      this.updateDistribution();
    }
    updateDistribution(){
      if(!this.hasAttribute("overview"))return;
      this.querySelectorAll("button[data-lane]").forEach((button,index)=>{
        const lane=lanes[index];
        const percent=this.distribution?.[lane.id] || "—";
        button.querySelector(".ri-eng").textContent=percent;
        const action=this.dataset.selected===lane.id?t("Clear filter", "取消筛选，查看全部路径"):t("Show this route only", "只看这条路径");
        button.setAttribute("aria-label",lane.label+(percent==="—"?t(", no data", "，暂无数据"):t(", share ", "，占比 ")+percent)+t(", ", "，")+action);
      });
    }
    activate(key,toggle=true){
      this.choose(key,toggle);
      const selected=this.dataset.selected || "";
      this.dispatchEvent(new CustomEvent("instrument-select",{bubbles:true,detail:selected}));
      if(this.hasAttribute("overview")){
        this.dispatchEvent(new CustomEvent("overview-route-change",{bubbles:true,detail:selected || "all"}));
      }
    }
    choose(key,toggle=true){
      const lane=toggle && this.dataset.selected===key?null:lanes.find(item=>item.id===key);
      const selected=lane?.id || "";
      if(selected)this.dataset.selected=selected;else delete this.dataset.selected;
      this.style.setProperty("--ri-pointer",(lane?.point ?? -151)+"deg");
      this.style.setProperty("--ri-active-color",lane?.color || lanes[0].color);
      this.querySelectorAll("[data-branch]").forEach(branch=>branch.classList.toggle("ri-active",branch.dataset.branch===selected));
      this.querySelectorAll("[data-lane]").forEach(button=>button.setAttribute("aria-pressed",String(button.dataset.lane===selected)));
      const info=lane?.info || "";
      const readout=this.querySelector(".ri-readout");
      if(readout)readout.textContent=info;
      this.updateDistribution();
      return info;
    }
  }
  if(!customElements.get("chat-route-instrument"))customElements.define("chat-route-instrument",ChatRouteInstrument);
})();

