export const NOISE = `
float hash(vec2 p){ p=fract(p*vec2(123.34,456.21)); p+=dot(p,p+45.32); return fract(p.x*p.y); }
float vnoise(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x),f.y); }
float fbm(vec2 p){ return vnoise(p)*.55+vnoise(p*2.1+7.)*.3+vnoise(p*4.3+3.)*.15; }
`;
export const SCENE_VERT = `#version 300 es
in vec2 aPosition; in vec2 aUV; out vec2 vUv;
void main(){ vUv=aUV; gl_Position=vec4(aPosition.x*2.-1.,1.-aPosition.y*2.,0.,1.); }`;
export const SCENE_FRAG = `#version 300 es
precision highp float;
in vec2 vUv; out vec4 finalColor;
uniform sampler2D uA,uAd,uB,uBd;
uniform float uMix,uTime,uFog,uWater,uDim,uGlow,uFlicker,uSoft,uDesat; uniform vec2 uPar,uFit,uPan; uniform vec3 uFogColor; uniform vec4 uFlash;
${NOISE}
vec3 look(sampler2D tex,sampler2D dep,vec2 uv,out float d){
  vec2 p=uv; d=0.;
  for(int i=0;i<5;i++){ d=texture(dep,p).r; p=uv-uPar*(d-.42); }
  float ground=smoothstep(.62,.95,uv.y)*uWater;
  p.x+=sin(uv.y*150.+uTime*1.5)*.0011*ground; p.y+=sin(uv.x*46.+uTime*1.1)*.0009*ground;
  vec3 c=texture(tex,p).rgb;
  float hi=max(c.r,max(c.g,c.b)),lo=min(c.r,min(c.g,c.b));
  float lit=smoothstep(.22,.55,hi-lo)*smoothstep(.3,.75,hi);
  float fl=vnoise(vec2(uTime*3.1,floor(p.x*5.)*7.3))*.65+vnoise(vec2(uTime*9.,floor(p.x*5.)*3.))*.35;
  c*=1.+lit*(fl-.42)*uFlicker;
  vec3 b=textureLod(tex,p,4.6).rgb*.6+textureLod(tex,p,6.2).rgb*.4;
  c+=b*b*(uGlow+lit*.12)*(.85+fl*.3*uFlicker);
  c=mix(c,textureLod(tex,p,3.4).rgb*.75,uSoft);
  return c; }
void main(){
  vec2 uv=(vUv-.5)*uFit+.5+uPan; float da,db; float m=uMix; vec3 c;
  float n=fbm(uv*vec2(5.,3.4)+3.);
  if(m<=0.) c=look(uA,uAd,uv,da);
  else if(m>=1.){ c=look(uB,uBd,uv,db); da=db; }
  else { vec3 a=look(uA,uAd,uv,da),b=look(uB,uBd,uv,db);
    float e=smoothstep(0.,.2,m*1.4-n*.9-distance(uv,vec2(.5))*.25);
    c=mix(a,b,e); c+=vec3(.55,.62,.85)*e*(1.-e)*1.3; da=mix(da,db,e); }
  float drift=fbm(uv*vec2(2.6,5.)+vec2(uTime*.022,uTime*.006))*.7+fbm(uv*vec2(5.,8.)-vec2(uTime*.035,0.))*.5;
  float band=smoothstep(.2,.72,uv.y)*(1.-smoothstep(.0,.62,da))*.9+.12*smoothstep(.75,1.,uv.y);
  c=mix(c,uFogColor,clamp(drift*band*uFog,0.,.75));
  vec2 q=vUv-.5; c*=1.-dot(q,q)*.75; c*=uDim;
  c=mix(c,vec3(dot(c,vec3(.3,.55,.15))),uDesat);
  c=mix(c,uFlash.rgb,uFlash.a);
  c+=(hash(vUv*vec2(1921.,1083.)+fract(uTime))-.5)*.022;
  finalColor=vec4(c,1.); }`;
export const ACTOR_VERT = `#version 300 es
in vec2 aPosition; in vec2 aUV; out vec2 vUv;
uniform mat3 uProjectionMatrix,uWorldTransformMatrix,uTransformMatrix;
uniform float uTime,uSeed,uSway,uBreath,uLean; uniform vec2 uSize;
void main(){ vUv=aUV; vec2 p=aPosition; float h=1.-aUV.y; float t=uTime+uSeed;
  float b=sin(t*1.75)*uBreath;
  p.y-=h*uSize.y*(.0085*b); p.x+=(aUV.x-.5)*uSize.x*.012*b*sin(3.14159*min(1.,h*1.15));
  p.x+=(sin(t*.9+h*2.2)*.0065*uSway+uLean)*h*h*uSize.y;
  float edge=abs(aUV.x-.5)*2.; p.y+=sin(t*2.3+aUV.x*9.)*edge*edge*uSize.y*.006*uSway;
  gl_Position=vec4((uProjectionMatrix*uWorldTransformMatrix*uTransformMatrix*vec3(p,1.)).xy,0.,1.); }`;
export const ACTOR_FRAG = `#version 300 es
precision highp float;
in vec2 vUv; out vec4 finalColor;
uniform sampler2D uTexture; uniform float uTime,uAlpha,uDissolve,uLight; uniform vec4 uFlashC,uOutline; uniform vec3 uTintC,uEdge; uniform vec2 uSize;
${NOISE}
void main(){
  vec4 c=texture(uTexture,vUv); float a0=c.a;
  c.rgb*=uTintC*mix(1.,.72+.38*(1.-vUv.y),.55)*uLight;
  c.rgb=mix(c.rgb,uFlashC.rgb*c.a,uFlashC.a);
  if(uOutline.a>0.){ float o=0.; for(int i=0;i<10;i++){ float g=float(i)*.62832; o=max(o,texture(uTexture,vUv+vec2(cos(g),sin(g))*1.7/uSize).a*.75); o+=texture(uTexture,vUv+vec2(cos(g),sin(g))*6./uSize).a*.018; }
    float k=clamp(o,0.,1.)*(1.-a0)*uOutline.a; c+=vec4(uOutline.rgb*k,k*.7); }
  if(uDissolve>0.){ float n=fbm(vUv*uSize/62.)*.72+vUv.y*.28; float e=uDissolve*1.18-.06; float keep=smoothstep(e-.015,e+.015,n);
    float rim=smoothstep(e+.13,e,n)*keep; c.rgb=mix(c.rgb,uEdge*1.7*c.a,rim); c*=keep; }
  finalColor=c*uAlpha; }`;
