(() => {
  const { t } = window.SpecI18n;
  const tilt = 0.47;
  const ink = "#514b42";
  const routes = [
    {
      id: "direct", label: "DIRECT", name: t("Small model", "小模型直接执行"),
      ink: "#a4573e", tint: "#e7c4ad", trace: "#c1896d", x: 416, y: 54,
      track: [[235,134],[348,80.89],[348,72],[396,49.44],[416,58.84]],
      glyph: '<path d="M2 -8 -6 1 H-1 L-3 8 7 -3 H2 Z" fill="currentColor"/>'
    },
    {
      id: "review", label: "REVIEW", name: t("Small model drafts, large model reviews", "小模型起草，大模型审核"),
      ink: "#506e57", tint: "#c8d3c1", trace: "#829a81", x: 497, y: 120,
      track: [[244,145],[335,102.23],[386,126.20],[422,109.28],[458,126.20],[497,107.87]],
      glyph: '<g fill="none" stroke="currentColor" stroke-width="1.8"><rect x="-9" y="-7" width="12" height="11" rx="1.5"/><path d="M6 -3 H9 V8 H-3 V6"/></g>'
    },
    {
      id: "strong", label: "EXPERT", name: t("Large model", "大模型直接执行"),
      ink: "#70617d", tint: "#d8cfdc", trace: "#a094aa", x: 417, y: 189,
      track: [[239,145],[343,193.88],[373,179.78],[396,190.59],[417,180.72]],
      glyph: '<g fill="none" stroke="currentColor" stroke-width="1.6"><path d="m0 -10 9 5 v10 l-9 5 -9 -5 V-5 Z M-9 -5 0 0 9 -5 M0 0 V10"/></g>'
    }
  ];

  // Bring the output chips closer and place their captions above them on narrow cards.
  const compactGeometry = [
    {x: 365, y: 65, track: [[235,132],[320,92.05],[320,82],[345,70.25],[354,74.48],[365,69.31]]},
    {x: 413, y: 123, track: [[244,145],[329,105.05],[361,120.09],[378,112.1],[396,120.56],[413,112.57]]},
    {x: 369, y: 184, track: [[239,145],[321,183.54],[338,175.55],[355,183.54],[369,176.96]]}
  ];
  const compactRoutes = routes.map((route, i) => ({...route, ...compactGeometry[i]}));

  const n = v => +v.toFixed(2);
  const line = points => points.map(([x,y],i) => (i ? "L" : "M") + n(x) + " " + n(y)).join("");
  const polygon = (points, fill, edge = "none", weight = 0.85) =>
    '<path d="' + line(points) + 'Z" fill="' + fill + '" stroke="' + edge + '" stroke-width="' + weight + '" stroke-linejoin="round"/>';
  const lower = (p, height) => [p[0], p[1] + height];

  function corners(x,y,r,cut = 4) {
    const plane = [[cut,0],[r-cut,0],[r,cut],[r,r-cut],[r-cut,r],[cut,r],[0,r-cut],[0,cut]];
    return plane.map(([u,v]) => [x+u-v, y+tilt*(u+v-r)]);
  }

  function face(x,y,r) {
    return 'matrix(1 ' + tilt + ' -1 ' + tilt + ' ' + x + ' ' + n(y-r*tilt) + ')';
  }

  function plate(x,y,r,cut,depth,top,left,right,edge = ink) {
    const pts = corners(x,y,r,cut);
    let sides = "";
    for(let i=1;i<=5;i++) {
      const a = pts[i], b = pts[i+1];
      sides += polygon([a,b,lower(b,depth),lower(a,depth)], i < 3 ? right : left, edge, .8);
    }
    return sides + polygon(pts,top,edge,1);
  }

  // A QFP lead bends off the carrier and rests flat on the substrate.
  function pins(x,y,r,count,length) {
    let leads = "";
    for(let pin=1;pin<=count;pin++) {
      for(const side of [-1,1]) {
        const t = (pin-.1)/(count+.8);
        const px = x+side*r*t, py = y+r*tilt*(1-t);
        const pts=[[px,py],[px+side*length*.45,py+length*tilt*.45],
          [px+side*length*.45,py+length*tilt*.45+3],[px+side*length,py+length*tilt+3]];
        leads += '<path d="' + line(pts.map(([a,b])=>[a+1,b+2])) + '" fill="none" stroke="#b0a998" opacity=".55" stroke-width="3.1"/>' +
          '<path d="' + line(pts) + '" fill="none" stroke="#6e675c" stroke-width="3" stroke-linejoin="round"/>' +
          '<path d="' + line(pts.map(([a,b])=>[a,b-.6])) + '" fill="none" stroke="#d9d0bb" stroke-width="1.25"/>';
      }
    }
    return leads;
  }

  function screws(side) {
    let hardware = "";
    for(const [u,v] of [[6,6],[side-6,6],[side-6,side-6],[6,side-6]]) {
      hardware += '<circle cx="'+u+'" cy="'+v+'" r="1.55" fill="#a69b85" stroke="#514c42" stroke-width=".55"/>'+
        '<path d="M'+(u-1)+' '+(v+.45)+'l2 -.9" stroke="#514c42" stroke-width=".55"/>';
    }
    return hardware;
  }

  function router() {
    const x=228, lid=81;
    const shadow = corners(x+6,151,99,6);
    let guides="";
    for(const dx of [-77,77]) guides += '<path d="M'+(x+dx)+' 81v56" stroke="#9d9486" stroke-dasharray="2 3" fill="none"/>';
    const copperPads = [];
    for(let u=11;u<83;u+=5) {
      copperPads.push('<path d="M'+u+' 87v-4l2 -2 M87 '+u+'h-4l-2 2" fill="none" stroke="#e8c09c" stroke-width=".9"/>');
    }
    return '<g class="router">'+
      '<g opacity=".18" filter="url(#shadow)">' + polygon(shadow,"#918777") + '</g>'+
      polygon(corners(x,145,103,4),"#ebe6d9","#baa98c",.75)+
      polygon(corners(x,145,99,3),"#eee9dc","#c4b8a2",.65)+
      pins(x,136,88,19,11)+
      plate(x,135,91,5,5,"#b4a992","#98927f","#8f8776")+
      plate(x,127,91,4,5,"url(#copper)","#bd785b","#9e634b","#785644")+
      '<g transform="'+face(x,127,91)+'">'+copperPads.join("")+'</g>'+
      guides+
      plate(x,110,82,4,6,"url(#metal)","#aaa99e","#8b8c81")+
      polygon(corners(x,110,75,5),"none","#8e9185",.7)+
      '<path d="M165 123.6l59 27.7m12-1.9 57-26.8" fill="none" stroke="#e7e5da" opacity=".8" stroke-width=".8"/>'+
      plate(x,101,72,3,5,"#c6c6b9","#979b8d","#83877a")+
      plate(x,79,lid,5,8,"url(#ceramic)","#d3cbb7","#c1b8a4")+
      polygon(corners(x,78,lid-2.8,5),"none","#fffdf2",1)+
      '<g transform="'+face(x,79,lid)+'">'+screws(lid)+
        '<use href="/static/mark.svg#s-routes" transform="translate(16.5 16.5) scale(.75)"/>'+
      '</g>'+
      '<path d="M175 171l-23 13h-24" stroke="#918373" stroke-width=".8" fill="none"/><circle cx="175" cy="171" r="1.45" fill="#817566"/>'+
      '<text class="router-label" x="124" y="198">ROUTER</text></g>';
  }

  function packet(d,color,offset) {
    return '<circle class="packet" r="1.45" fill="'+color+'"><animateMotion dur="9s" begin="-'+offset+'s" repeatCount="indefinite" path="'+d+'"/></circle>';
  }

  function incoming() {
    const traces = [];
    const layout = [
      [19,62,41,32,28], [7,70,55,34,26], [28,78,38,36,23],
      [5,112,34,27,41], [17,119,28,28,42], [0,126,51,29,38],
      [17,156,29,32,29], [0,164,51,34,29], [29,172,28,35,27],
      [10,194,43,38,24], [28,202,32,40,24]
    ];
    layout.forEach(([x,y,flat,rise,next],i) => {
      const a=x+flat,b=a+rise,c=b+next;
      const centerY=y-rise*tilt;
      const endY=centerY+(195-c)*tilt*(i<6 ? 1 : -1);
      const d=line([[x,y],[a,y],[b,centerY],[c,centerY],[195,endY],[237,endY]]);
      const emphasized=i===2 || i===6;
      traces.push('<path d="'+d+'" fill="none" stroke="'+(emphasized ? "#b69777" : "#beb39e")+'" stroke-width="'+(emphasized ? 1.1 : .8)+'"/>');
      if(x>4)traces.push('<circle cx="'+x+'" cy="'+y+'" r="1.7" fill="#f8f5ed" stroke="#b3a48a" stroke-width=".8"/>');
    });
    return '<g mask="url(#entry-mask)">'+traces.join("")+'</g>';
  }

  function tracks(lane) {
    const cords = [];
    for(const offset of [-3.7,0,3.7]) {
      const d = line(lane.track.map(([x,y])=>[x,y+offset]));
      cords.push('<path d="'+d+'" fill="none" stroke="'+(offset ? lane.trace : lane.ink)+'" stroke-width="'+(offset ? 0.8 : 1.4)+'" stroke-linejoin="round"/>');
      if (!offset) cords.push(packet(d,lane.ink,lane.y*.07));
    }
    return '<g class="lane lane-'+lane.id+'">'+cords.join("")+'</g>';
  }

  function output(lane, compact = false) {
    const { x,y,id,tint,ink: accent } = lane;
    const label = compact ?
      '<text class="node-label" text-anchor="middle" x="'+x+'" y="'+(y-29)+'" fill="'+accent+'">'+lane.label+'</text>' :
      '<path d="M'+(x+25)+' '+(y-14)+'l7 -4h6" stroke="'+lane.trace+'" stroke-width=".8" fill="none"/>'+
      '<text class="node-label" x="'+(x+43)+'" y="'+(y-14)+'" fill="'+accent+'">'+lane.label+'</text>';
    const hitbox = compact ? [x-36,y-40,72,58] : [x-33,y-31,135,50];
    return '<g class="lane node lane-'+id+'" data-route="'+id+'" role="button" tabindex="0" aria-label="'+lane.name+'">'+
      '<title>'+lane.name+'</title><rect x="'+hitbox[0]+'" y="'+hitbox[1]+'" width="'+hitbox[2]+'" height="'+hitbox[3]+'" fill="transparent"/>'+
      '<g opacity=".15" filter="url(#shadow)">'+polygon(corners(x+2,y+4,32,2),"#a39986")+'</g>'+
      pins(x,y,24,5,4)+
      plate(x,y-3,28,2,3,tint,tint,lane.trace,accent)+
      plate(x,y-10,24,2,5,"url(#ceramic)","#ddd5c6","#bdb6a6",ink)+
      '<g transform="matrix(.87 .409 -.87 .409 '+x+' '+(y-10)+')" color="'+accent+'">'+lane.glyph+'</g>'+
      label+
      '<path class="focus" d="'+line(corners(x,y-3,36,2))+'Z" fill="none" stroke="'+accent+'" stroke-dasharray="3 2"/></g>';
  }

  class RoutingTopology extends HTMLElement {
    static get observedAttributes() { return ["active","centered"]; }
    connectedCallback() {
      if (this.shadowRoot) {
        this.observeSize();
        return;
      }
      const root=this.attachShadow({mode:"open"});
      root.innerHTML = `
        <style>
          :host{display:block;width:100%;height:230px;min-width:0;container-type:inline-size}
          svg{display:block;width:100%;height:100%;overflow:visible}
          text{font:600 12px ui-monospace,SFMono-Regular,Consolas,monospace;letter-spacing:1px;user-select:none}
          .router-label{fill:#786d5d;font-size:11px}.lane{transition:opacity .23s}
          .node{cursor:pointer;outline:none}.focus{opacity:0}.node:focus-visible .focus,.node:hover .focus{opacity:.85}
          :host([active="direct"]) .lane:not(.lane-direct),:host([active="review"]) .lane:not(.lane-review),
          :host([active="strong"]) .lane:not(.lane-strong){opacity:.27}
          @container(max-width:400px){text{font-size:13.4px;letter-spacing:.7px}.router-label{font-size:12.4px}}
          @media(prefers-reduced-motion:reduce){.packet{display:none}.lane{transition:none}}
        </style>
        <svg viewBox="0 0 604 225" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" role="group" aria-label=t("Three model routes", "模型分工的三条路径")>
          <defs>
            <linearGradient id="ceramic" x1="0" y1="0" x2=".85" y2="1"><stop stop-color="#fffdf2"/><stop offset=".5" stop-color="#f4efe0"/><stop offset="1" stop-color="#e8dfcb"/></linearGradient>
            <linearGradient id="copper" x2=".7" y2="1"><stop stop-color="#e5b28e"/><stop offset="1" stop-color="#c88a67"/></linearGradient>
            <linearGradient id="metal" x2=".8" y2="1"><stop stop-color="#c5c6b9"/><stop offset=".58" stop-color="#e0dfd3"/><stop offset="1" stop-color="#adada0"/></linearGradient>
            <linearGradient id="entry-fade"><stop stop-color="#737373"/><stop offset=".3" stop-color="white"/></linearGradient>
            <mask id="entry-mask"><rect x="0" y="0" width="260" height="225" fill="url(#entry-fade)"/></mask>
            <filter id="shadow" x="-.2" y="-.4" width="1.4" height="1.8"><feGaussianBlur stdDeviation="1.8"/></filter>
          </defs>
          <g class="inputs">${incoming()}</g><g class="tracks"></g>${router()}<g class="outputs"></g>
        </svg>`;
      const activate = event => {
        const node=event.target.closest("[data-route]");
        if (!node || event.type === "keydown" && !["Enter"," "].includes(event.key)) return;
        event.preventDefault();
        this.dispatchEvent(new CustomEvent("route-select",{detail:node.dataset.route,bubbles:true,composed:true}));
      };
      root.addEventListener("click",activate);
      root.addEventListener("keydown",activate);
      this.observeSize();
    }
    observeSize() {
      this.resizeObserver ??= new ResizeObserver(() => this.syncLayout());
      this.resizeObserver.observe(this);
      this.motionPreference ??= window.matchMedia("(prefers-reduced-motion: reduce)");
      this.updateMotion ??= () => {
        const svg = this.shadowRoot.querySelector("svg");
        if (!this.inView || document.hidden || this.motionPreference.matches) svg.pauseAnimations();
        else svg.unpauseAnimations();
      };
      this.viewportObserver ??= new IntersectionObserver(entries => {
        this.inView = entries[entries.length-1].isIntersecting;
        this.updateMotion();
      });
      this.inView = false;
      this.viewportObserver.observe(this);
      this.motionPreference.addEventListener("change", this.updateMotion);
      document.addEventListener("visibilitychange", this.updateMotion);
      this.updateMotion();
      this.syncLayout();
    }
    disconnectedCallback() {
      this.resizeObserver?.disconnect();
      this.viewportObserver?.disconnect();
      this.motionPreference?.removeEventListener("change", this.updateMotion);
      document.removeEventListener("visibilitychange", this.updateMotion);
    }
    attributeChangedCallback(name) {
      if (name === "centered") this.syncLayout();
      else this.syncSelection();
    }
    syncLayout() {
      const root = this.shadowRoot;
      if (!root) return;
      let layout = "normal";
      if (this.hasAttribute("centered")) layout = this.clientWidth <= 650 ? "compact" : "wide";
      if (layout === this.layout) return;
      this.layout = layout;
      const svg = root.querySelector("svg");
      const compact = layout === "compact";
      const displayedRoutes = compact ? compactRoutes : routes;
      const focusedRoute = root.activeElement?.dataset.route;
      // Both centered viewBoxes share the ceramic lid's true horizontal center, x = 228.
      const viewBoxes = {normal: "0 0 604 225", wide: "-156 16 768 200", compact: "0 18 456 190"};
      svg.setAttribute("viewBox",viewBoxes[layout]);
      const inputs = root.querySelector(".inputs");
      if (layout === "wide") inputs.setAttribute("transform","translate(228 0) scale(1.59 1) translate(-228 0)");
      else inputs.removeAttribute("transform");
      root.querySelector(".tracks").innerHTML = displayedRoutes.map(tracks).join("");
      root.querySelector(".outputs").innerHTML = displayedRoutes.map(lane => output(lane, compact)).join("");
      this.syncSelection();
      if (focusedRoute) root.querySelector('[data-route="' + focusedRoute + '"]')?.focus({preventScroll:true});
    }
    syncSelection() {
      this.shadowRoot?.querySelectorAll("[data-route]").forEach(node=>{
        node.setAttribute("aria-pressed",String(node.dataset.route===this.getAttribute("active")));
      });
    }
  }

  if (!customElements.get("routing-topology")) customElements.define("routing-topology",RoutingTopology);
})();
