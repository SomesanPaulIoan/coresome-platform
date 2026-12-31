// An original architectural scale study. Metres, +Y up, +Z towards the pool.
// Immutable geometry for the full tour. A BVH keeps the CPU path independent of CUDA.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <vector>
using namespace std;
struct P {
    float x,y,z;
    float operator[](int i)const{return i==0?x:i==1?y:z;}
    P operator+(P b)const{return {x+b.x,y+b.y,z+b.z};}
    P operator-(P b)const{return {x-b.x,y-b.y,z-b.z};}
    P operator*(P b)const{return {x*b.x,y*b.y,z*b.z};}
    P operator*(float t)const{return {x*t,y*t,z*t};}
    float dot(P b)const{return x*b.x+y*b.y+z*b.z;}
    P cross(P b)const{return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
    P unit()const{return *this*(1.f/sqrtf(dot(*this)));}
};
const P up{0,1,0},white{1,1,1}, sand{.82,.70,.54},oak{.51,.245,.097},metal{.06,.044,.035},
        lime{.89,.84,.72},pine{.078,.12,.064},cream{.94,.83,.65},rust{.67,.154,.04};
constexpr float eps=.0003f;
float clamp1(float t){return min(1.f,max(0.f,t));}
float sq(float t){return t*t;}
P mix(P a,P b,float t){return a*(1-t)+b*t;}
struct Box {P a,b,c; int material;};
struct Node {P a,b; int first,last,left=-1,right=-1;};
vector<Box> shapes;
vector<Node> tree;
int build(int start,int end){
    int id=tree.size();tree.emplace_back();
    P a=white*1e5f,b=a*(-1);
    for(int i=start;i<end;i++){
        P u=shapes[i].a,v=shapes[i].b;
        a={min(a.x,u.x),min(a.y,u.y),min(a.z,u.z)};
        b={max(b.x,v.x),max(b.y,v.y),max(b.z,v.z)};
    }
    Node n{a,b,start,end};
    if(end-start>4){
        int mid=(start+end)/2; P size=b-a;
        int k=size.x>size.z?0:2;if(size.y>size[k])k=1;
        nth_element(shapes.begin()+start,shapes.begin()+mid,shapes.begin()+end,[k](const Box &u,const Box &v){
            return u.a[k]+u.b[k]<v.a[k]+v.b[k];
        });
        n.left=build(start,mid);n.right=build(mid,end);
    }
    tree[id]=n;return id;
}
struct Ray {
    P p,d,inv;
    Ray(P p,P d):p(p),d(d),inv{1.f/d.x,1.f/d.y,1.f/d.z}{}
    float hit(P a,P b)const{
        P u=(a-p)*inv,v=(b-p)*inv;
        float lo=max(max(min(u.x,v.x),min(u.y,v.y)),min(u.z,v.z));
        float hi=min(min(max(u.x,v.x),max(u.y,v.y)),max(u.z,v.z));
        return hi>=lo && hi>eps?max(0.f,lo):1e8f;
    }
};
struct Pick{float t=1e6f;int index=-1;};
void test(const Ray &r,Pick &h,int id,bool shadow){
    auto &n=tree[id];
    if(r.hit(n.a,n.b)>=h.t)return;
    if(n.left!=-1){
        test(r,h,n.left,shadow);
        if(!shadow||h.index<0)test(r,h,n.right,shadow);
    }else for(int i=n.first;i<n.last;i++){
        auto &s=shapes[i];if(shadow&&s.material==1)continue;
        float t=r.hit(s.a,s.b);
        if(t>eps&&t<h.t){h={t,i};if(shadow)return;}
    }
}
void box(P p,P dim,P c,int mat=0){
    shapes.push_back({p-dim*.5f,p+dim*.5f,c,mat});
}
void geometry(){
    // Promontory, terrace and infinity pool.
    mt19937 gen(612);
    auto rnd=[&](){return float(gen()%10000)/10000;};
    box({0,-4,1},{22,7.6f,19},sand*.71f);
    for(int i=0;i<240;i++){
        float a=rnd()*6.283f,rad=11+1.6f*rnd(),h=1+6*rnd();
        box({rad*cosf(a),-8+h*.5f,rad*sinf(a)+1},{1+2*rnd(),h,1+2*rnd()},sand*(.35f+.34f*rnd()));
    }
    box({0,-.17f,-1.7f},{22,.34f,13.6f},lime,2);
    for(int i:{-1,1})box({9.f*i,-.17f,7.55f},{4,.34f,4.9f},lime,2);
    box({0,-.17f,10.22f},{22,.34f,.45f},lime,2);
    box({0,-.08f,7.55f},{14,.05f,4.9f},{.025,.51,.51},3);
    // Flat cantilevered slabs, travertine walls, columns and oak screens.
    box({0,3.54f,0},{17,.4f,9},lime,2);
    box({-2.2f,6.68f,0},{12.6,.38f,8.5f},lime,2);
    box({0,1.68f,-3.3f},{14,3.36f,.25f},sand,2);
    box({-2.2f,5.1f,-3.1f},{10.4f,2.96f,.23f},sand,2);
    for(int i:{-1,1}){
        box({i*7.f,1.7f,0},{.35f,3.4f,7.15f},lime,2);
        box({i*5.f-2.2f,5.1f,0},{.34f,3.f,6.6f},lime,2);
        for(float z:{-3.32f,3.4f})box({i*7.7f,1.67f,z},{.13f,3.34f,.13f},metal);
        for(int8_t j=0;j<20;j++)
            box({7.28f*i,1.68f,3.15f-.26f*j},{.29f,3.36f,.069f},oak,4);
        for(int j=0;j<13;j++)
            box({-2.2f+i*5.31f,5.12f,2.94f-.24f*j},{.29f,2.76f,.06f},oak,4);
    }
    for(int j=0;j<=8;j++){
        float x=-6.8f+1.7f*j;
        if(j!=4)box({x,1.68f,3.12f},{.055f,3.36f,.08f},metal);
        if(j!=3&&j!=4&&j<8) box({x+.85f,1.68f,3.12f},{1.65f,3.3f,.04f},{.5,.67,.67},1);
    }
    for(int j=0;j<6;j++){
        float x=-6.2f+1.61f*j;
        box({x,5.1f,3.0f},{1.58f,2.72f,.06f},{.45,.64,.65},1);
        box({x-.81f,5.1f,3.f},{.06f,2.8f,.08f},metal);
    }
    for(float x:{-6.75f,-1.9f,1.25f}){
        for(int i=0;i<11;i++)box({x+.117f*i,5.1f,3.23f},{.061f,2.75f,.2f},oak,4);
    }
    for(int i=0;i<5;i++){
        box({-4.f+2.f*i,4.24f,4.22f},{1.98f,1.02f,.04f},{.63,.8,.83},1);
        box({-5.f+2.f*i,4.24f,4.22f},{.035f,1.02f,.04f},metal);
    }
    box({0,4.75f,4.22f},{10,.04f,.04f},metal);
    for(int i=0;i<54;i++)box({-6.8f+.17f*i,1.67f,-3.58f},{.07f,3.34f,.26f},oak,4);
    box({4.98,1.6,-3.5},{2.5,3.2,.3},oak,4);
    box({4.24,1.4,-3.68},{.045,1.4,.05},metal);
    for(int j=0;j<6;j++)box({5,-.05f+.022f*j,-7.7f+.64f*j},{3.6,.16f,.60f},cream,2);
    for(int i=0;i<5;i++){
        box({-5.7f+i*1.86f,5.1f,-3.25f},{1.4f,1.57f,.1f},oak);
        box({-5.7f+i*1.86f,5.1f,-3.34f},{1.16f,1.38f,.06f},P{.04,.11,.15});
        box({-5.7f+i*1.86f,4.4f,-3.52f},{1.62f,.1f,.52f},lime,2);
    }
    box({4.98,3.1,-4.13},{4.5,.19,1.25},sand,2);
    box({7.7,.44,-5.54},{1.76,.88,2.1},sand,2);
    for(int i=0;i<26;i++)box({7.67f+(rnd()-.5f)*1.5f,.92f, -5.51f+(rnd()-.5f)*1.8f},{.4f,.9f*rnd(),.35f},pine);
    // Walkable stairs on the west elevation.
    for(int j=0;j<19;j++){
        float y=.195f*(j+1),z=3.79f-.36f*j;
        box({-8.5f,y,z},{1.73f,.115f,.37f},sand,2);
        box({-9.36f,y+.46f,z},{.055f,.95f,.055f},metal);
        box({-9.36f,y+.95f,z},{.1f,.08f,.37f},oak);
    }
    // Salon, two sofas, a travertine table, rug and wall picture.
    box({.2,.02,.28},{7.4,.04,4.4},{.64,.46,.32});
    box({0,.34,1.4},{2,.25,1.26},sand,2);
    box({0,.16,1.4},{1.45,.28,.7},metal);
    for(int i:{-1,1}){
        box({2.67f*i,.3,.2},{1.2,.46,3.6},cream);
        box({3.19f*i,.67,.2},{.28,.75,3.6},cream);
        for(int j=0;j<3;j++)box({2.88f*i,.72f,-1+j*1.17f},{.35f,.48f,1.10f},j==1?rust:lime);
        for(float z:{1.97f,-1.56f})box({2.68f*i,.52f,z},{1.13,.53,.2},cream);
    }
    box({.1,1.62,-3.12},{4.2,2.1,.12},metal);
    box({.1,1.62,-3.03},{4,1.9,.1},rust);
    for(int i=0;i<4;i++)box({-.9f+.61f*i,1.62f,-2.97f},{.3f,1.94f,.03f},cream);
    for(int i=0;i<9;i++){
        float x=-5.4f+(i%3)*5.35f,z=-2.2f+(i/3)*2.3f;
        box({x,3.28f,z},{.26f,.1f,.18f},{1,.61,.23},5);
    }
    for(P v:array<P,6>{{{-9.5f,0,-6},{9,0,-5},{9.5f,0,-3},{9.8f,0,4},{-10,0,6},{-9.2f,0,7.7f}}}){
        float h=4.8f+rnd()*3;
        box(v+P{0,.73f,0},{.17,1.46,.17},oak);
        for(int j=0;j<95;j++){
            float y=rnd(),r=.68f*sqrtf(1-y*y),w=.12f+r*rnd();
            box(v+P{r*(rnd()-.5f),1+y*h,r*(rnd()-.5f)},{w,.44f+rnd()*.8f,w},pine*(.62f+rnd()*.65f));
        }
    }
    build(0,shapes.size());
}
float clockT,blue;
P sun;
P radiance(P p,P d,int depth){
    Ray ray(p,d);Pick hit;
    test(ray,hit,0,false);
    float t=d.y<-.00001f?(-6.3f-p.y)/d.y:1e7f;
    if(hit.index<0||t<hit.t){
        P horizon=mix({1.6f,1.53f,1.37f},{1.6,.64,.33},blue);
        P zenith=mix({.21,.56,.87},{.09,.12,.27},blue);
        float dist=powf(clamp1(d.dot(sun)),160);
        P c=mix(horizon,zenith,sqrtf(clamp1(2.42f*d.y)))+P{1,.8,.41}*(3*dist);
        if(d.y<0&&t>0){
            P q=p+d*t;
            float w=sin(.7f*q.x+sin(.22f*q.z)+2.4f*clockT)+sin(.43f*q.x+4*q.z-clockT+3*sin(.68f*q.x+q.z));
            w=.59f*w+.67f*sinf(q.z*11.3f+q.x*3.f+2*sinf(q.x*4.f-q.z+clockT));
            float k=clamp1(2.f*fabsf(d.y));
            P water=mix(P{.018,.33,.41},P{.025,.074,.12},blue);
            float light=powf(clamp1(d.x*sun.x+d.z*sun.z),24);
            c=mix(horizon*.62f,water*(.76f+.10f*w),clamp1(2.6f*sqrtf(k)))+
                P{1,.77,.45}*(light*max(0.f,w-.81f)*1.5f);
        }
        return c;
    }
    const Box &s=shapes[hit.index];
    P q=p+d*hit.t;
    P n{};
    float nearest=100;
    for(int k=0;k<3;k++){
        float f=min(abs(q[k]-s.a[k]),abs(q[k]-s.b[k]));
        if(f<nearest){nearest=f;n={float(k==0),float(k==1),float(k==2)};if(n.dot(d)>0)n=n*(-1);}
    }
    P reflected=d-n*(2*n.dot(d));
    if(s.material==1 && depth<3){
        P outside=depth?P{.52,.64,.72}:radiance(q+n*.002f,reflected,depth+1);
        P inside=radiance(q+d*.002f,d,depth+1);
        float reflect=.17f+.66f*powf(1-abs(d.dot(n)),4);
        return mix(inside*P{.81,.94,.96},outside,reflect);
    }
    if(s.material==3){
        float u=14*q.z+q.x+clockT*2.7f,w=6*q.x-2*q.z-3*clockT;
        P normal=P{.011f*sin(w+cosf(u))+.009f*cosf(u),1,.025f*sin(u+sin(w)+.7f*cosf(w+3*u))}.unit();
        P bounce=depth>1?P{.58,.72,.72}:radiance(q+up*.005f,d-normal*(2*d.dot(normal)),depth+1);
        float caustic=.17f*sq(sinf(w+cosf(u)*1.6f));
        return mix(s.c*(.70f+caustic-blue*.53f),bounce,.24f+.65f*powf(1.f-abs(normal.dot(d)),4));
    }
    if(s.material==5)return s.c*(3+blue*8);
    float brightness=max(0.f,n.dot(sun));
    if(brightness>0){
        Pick h;test(Ray(q+n*.002f,sun),h,0,true);
        if(h.index>=0)brightness=0;
    }
    float inside=clamp1((3.45f-abs(q.z))*1.6f)*clamp1(7-abs(q.x))*clamp1(6.5f-q.y);
    float ground=clamp1(q.y*4);
    float ao=(.78f+.22f*ground)*(1-.44f*inside);
    if(abs(q.y)<.06f&&abs(q.x)<8)ao*=.86f+.14f*clamp1(abs(q.z-3.1f));
    if(abs(q.z)<4.4f && abs(q.x)<8.6f){
        float ceiling=q.y>3.64f?6.49f:3.34f;
        float gap=max(.0f,ceiling-q.y);
        if(n.y>-.8f)ao*=.47f+.53f*clamp1(gap*.68f);
        if(n.y>.9f)ao*=.48f+.52f*clamp1(abs(abs(q.z)-3.12f)*2.1f);
    }
    if(abs(q.y)<.045f)ao*=.61f+.39f*clamp1(2.3f*abs(abs(q.x)-7.2f)+max(0.f,abs(q.z)-3.4f));
    P ambient=mix({.245,.314,.407},{.026,.041,.092},blue)*((.82f+n.y*.23f+n.z*.09f)*ao);
    P light=ambient+mix({1.38,.93,.59},{.33,.105,.043},blue)*brightness;
    if(blue>0){
        light=light+P{1,.5,.21}*(blue*inside*.76f);
        if(q.z>2.8f&&q.z<5.2f)light=light+P{1,.48,.12}*(blue*.35f*sq(cosf(q.x*1.3f))*clamp1(5-q.z));
    }
    float grain=1;
    if(s.material==2){
        float x=n.x?q.z:q.x,y=n.y?q.z:q.y;
        float line=min(abs(remainderf(x,.92f)),abs(remainderf(y,.46f)));
        grain=(line<.004f?.87f:1.f)+.015f*sinf(y*120+x*21)*cosf(x*41);
    }else if(s.material==4)grain=1+.09f*sinf(115*q.x+111*q.z+sinf(3.2f*q.y));
    return s.c*light*grain;
}
struct Track{P from,to,aim,goal;float lens;};
Track paths[]={
    {{17,5.7,-20},{3.5,2,-16},{1,2,-1},{2,2,-2},1.53},
    {{-17,2,-9},{-15,4,11},{-6,3,0},{-5,2,2},.94},
    {{-14,4.1,19},{-2,2.1,22},{0,1.7,1},{0,1.9,1},1.54},
    {{19,21,18},{-6,23,21},{0,1,1},{0,0,1},1.65},
    {{5.9,.61,9.3},{-4.9,1.12,8.7},{1.7,1.6,3},{-1.6,1.85,3},1.04},
    {{-.81,1.20,-2.95},{.65,1.47,4.12},{.2,1.1,2},{.36,1.02,10},.86},
    {{12,6,19},{6,2.3,18},{0,1.45,0},{0,2.08,1.7},1.5}
};
int main(int argc,char **argv){
    if(argc!=6)return 2;
    int w=atoi(argv[1]),h=w*9/16,shot=atoi(argv[2]),first=atoi(argv[3]),count=atoi(argv[4]),aa=atoi(argv[5]);
    if(w<160||w>1920||w%16||shot<0||shot>6||first<0||count<=0||count+first>120||aa<1||aa>4)return 2;
    geometry();vector<unsigned char> data(3*w*h);
    auto path=paths[shot];
    for(int i=first;i<first+count;i++){
        clockT=i/24.f;
        float t=i/119.f;t=t*t*(3-2*t);
        blue=shot==6?.52f+.46f*t:0;
        sun=P{-.69f,.43f-blue*.38f,.49f}.unit();
        P eye=mix(path.from,path.to,t),look=mix(path.aim,path.goal,t);
        P z=(look-eye).unit(),x=z.cross(up).unit(),y=x.cross(z);
        #pragma omp parallel for schedule(dynamic,8)
        for(int v=0;v<h;v++)for(int u=0;u<w;u++){
            P pixel{};
            for(int j=0;j<aa;j++){
                float du=(j+.5f)/aa,dv=((j*3)%aa+.5f)/aa;
                P d=(z*path.lens+x*((u+du-w*.5f)*2.f/w)+y*((h*.5f-v-dv)*2.f/w)).unit();
                pixel=pixel+radiance(eye,d,0);
            }
            for(int k=0;k<3;k++){
                float c=pixel[k]*(1.f/aa)*(1-.32f*(sq(float(u)/w-.5f)+sq(float(v)/h-.5f)));
                float film=clamp1((c*(2.51f*c+.03f))/(c*(2.43f*c+.59f)+.14f));
                data[3*(v*w+u)+k]=roundf(254*sqrtf(film));
            }
        }
        if(fwrite(data.data(),1,data.size(),stdout)!=data.size())return 1;
    }
}
