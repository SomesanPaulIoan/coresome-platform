// CPU product study. Coordinates in centimetres. Analytic glass / liquid / air interfaces,
// strip lights, an engraved metal cylinder and a separate monochrome print plate.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>
using namespace std;
struct Vec {
    double x,y,z;
    Vec operator+(Vec b)const{return {x+b.x,y+b.y,z+b.z};}
    Vec operator-(Vec b)const{return {x-b.x,y-b.y,z-b.z};}
    Vec operator*(double t)const{return {x*t,y*t,z*t};}
    Vec operator*(Vec b)const{return {x*b.x,y*b.y,z*b.z};}
    double dot(Vec b)const{return x*b.x+y*b.y+z*b.z;}
    Vec norm()const{return *this*(1/sqrt(dot(*this)));}
};
const Vec white{1,1,1}, sky{.38,.68,1}, ice{.60,.84,1};
constexpr double pi=3.14159265358979, eps=.0001;
double sweep;
unsigned char ink[1024*1024];
double sq(double t){return t*t;}
double band(double t,double a){double u=t/a;return 1/(1+sq(sq(u)));}
double soft(double x){return min(1.,max(0.,x));}
Vec env(Vec d,Vec p){
    double x=atan2(d.x,d.z)+p.x*.016;
    double y=d.y+.025*p.y;
    double line=band(x-1.42-.35*sweep,.064)*band(y-.23,.59);
    double edge=band(x+1.81-.22*sweep,.32)*band(y-.26,.58);
    double top=band(y-.91,.085);
    double slash=band(x-2.41+.34*y-.9*sweep,.025);
    double bounce=band(x+.62+sweep,.095)*band(y,.52);
    Vec base=sky*(.045+.08*max(0.,y))+ice*(.28*band(y-.66,.19));
    if(d.z<-.4){
        double u=p.x-d.x*(p.z+12)/d.z, v=p.y-d.y*(p.z+12)/d.z;
        double glow=exp(-sq((u+2-4*sweep)/8)-sq((v-3)/7));
        base=Vec{.002,.012,.044}+Vec{.065,.31,.64}*glow+ice*(.85*band(v-.26*u-1.7*sweep-1,1.3)*glow);
    }
    return base+white*(line*9+top*3+slash*3.4+bounce*2)+ice*(edge*4.8);
}
struct Hit{double t=1e6;Vec n{};int id=0;};
struct Plane{Vec n;double b;};
vector<Plane> planes[2];
void vessel(int i,double a,double b,double c,double r,double cy){
    for(int k=0;k<3;k++) for(int j=0;j<20;j++){
        double t=j*pi/10;
        Vec n{cos(t),sin(t),0};
        if(k==1)n={sin(t),0,cos(t)};
        if(k==2)n={0,sin(t),cos(t)};
        planes[i].push_back({n,abs(n.x)*(a-r)+abs(n.y)*(b-r)+abs(n.z)*(c-r)+r+cy*n.y});
    }
}
void bottle(Hit& h,Vec p,Vec d,int i){
    double near=-1e6,far=1e6; Vec a{},b{};
    for(auto &face:planes[i]){
        double t=face.b-p.dot(face.n),v=d.dot(face.n);
        if(abs(v)<1e-10){if(t<0)return;continue;}
        double u=t/v;
        if(v<0 && u>near){near=u;a=face.n;}
        if(v>0 && u<far){far=u;b=face.n;}
        if(near>far)return;
    }
    if(near>eps && near<h.t)h={near,a,i+1};
    else if(far>eps && far<h.t)h={far,b,i+1};
}
void cylinder(Hit &h,Vec p,Vec d,double r,double y0,double y1,int id){
    double a=sq(d.x)+sq(d.z),b=p.x*d.x+p.z*d.z,c=sq(p.x)+sq(p.z)-r*r,f=b*b-a*c;
    if(f<0||a<1e-10)return;
    double t=(-b-sqrt(f))/a,y=p.y+d.y*t;
    if(t>eps&&t<h.t&&y>=y0&&y<=y1){
        Vec q=p+d*t;
        double v=id==4?.017*sin(atan2(q.z,q.x)*156):0;
        h={t,Vec{q.x-v*q.z,0,q.z+v*q.x}.norm(),id};
    }
    if(abs(d.y)<1e-10)return;
    double top=d.y<0?y1:y0;
    t=(top-p.y)/d.y;
    if(t>eps&&t<h.t&&sq(p.x+d.x*t)+sq(p.z+d.z*t)<r*r)h={t,{0,d.y<0?1.:-1.,0},id};
}
Vec ray(Vec p, Vec d, int medium, int depth, double importance, Vec back={}){
    if(depth>9||importance<.004)return env(d,p)*.32;
    Hit hit;
    bottle(hit,p,d,0);
    if(medium)bottle(hit,p,d,1);
    if(!medium){
        cylinder(hit,p,d,1.05,5.90,6.31,3);
        cylinder(hit,p,d,1.53,6.30,8.52,4);
        cylinder(hit,p,d,1.49,8.52,8.555,3);
        if(d.y<0){
            double t=-p.y/d.y;
            if(t>eps&&t<hit.t)hit={t,{0,1,0},5};
        }
    }
    if(!hit.id){
        if(!depth)return back;
        return env(d,p);
    }
    Vec q=p+d*hit.t,n=hit.n;
    if(d.dot(n)>0)n=n*(-1);
    double cosi=-d.dot(n);
    Vec refl=d+n*(2*cosi);
    if(hit.id==5){
        if(!depth&&sq(q.x)+sq(q.z)>145)return back;
        double ao=1-.86*exp(-sq(q.x/3.5)-sq(q.z/2.1));
        Vec ground=Vec{.006,.025,.048}*(.5+ao)+sky*(.24*band(q.z+2.7,.28));
        Vec color=ground*ao+ray(q+n*.001,refl,0,depth+1,importance*.3)*(.08+.52*pow(1-cosi,4));
        double fade=depth?0:soft((sq(q.x)+sq(q.z)-28)/100);
        return color*(1-fade)+back*fade;
    }
    if(hit.id>=3){
        Vec spec=env(refl,q)*.42+env((refl+Vec{.04,.01,0}).norm(),q)*.29+env((refl-Vec{.04,.01,0}).norm(),q)*.29;
        double v=atan2(q.x,q.z);
        double grain=.90+.08*sin(148*q.y+sin(25*v))+.018*sin(q.y*545);
        return (spec*Vec{.68,.78,.91}+ice*(.05+.19*band(v-.59*sweep,.46)))*grain;
    }
    if(hit.id==1&&medium==0&&q.z>1.84){
        int u=int(512+q.x*162),v=int(512-(q.y-3.1)*162);
        if(u>=0&&u<1024&&v>=0&&v<1024&&ink[1024*v+u]>90)return ice*(1.15+.45*band(q.x-sweep*3,.7));
    }
    int next=hit.id==1?(medium?0:1):(medium==1?2:1);
    double ior[]={1,1.52,1.363};
    double eta=ior[medium]/ior[next],k=1-sq(eta)*(1-sq(cosi));
    double f0=sq((1-eta)/(1+eta)),f=k<0?1:f0+(1-f0)*pow(1-cosi,5);
    Vec color{};
    if(f>.001)color=ray(q+n*.001,refl,medium,depth+1,importance*f)*f;
    if(k>0)color=color+ray(q-n*.001,d*eta+n*(eta*cosi-sqrt(k)),next,depth+1,importance*(1-f))*(1-f);
    if(medium==2)color=color*Vec{exp(-1.6*hit.t),exp(-.51*hit.t),exp(-.19*hit.t)};
    if(medium==1)color=color*Vec{exp(-.14*hit.t),exp(-.05*hit.t),exp(-.025*hit.t)};
    return color;
}
int main(int argc,char**argv){
    if(argc!=6||fread(ink,1,sizeof ink,stdin)!=sizeof ink)return 1;
    int width=atoi(argv[1]),height=width*9/16,first=atoi(argv[2]),count=atoi(argv[3]),samples=atoi(argv[4]),shot=atoi(argv[5]);
    if(width<32||width>1920||samples<1||samples>8||count>480)return 2;
    vessel(0,3.05,3,1.89,.44,3.005);vessel(1,2.60,2.28,1.48,.67,3.24);
    vector<unsigned char> data(3*width*height);
    for(int f=first;f<first+count;f++){
        double t=f/119.,e=t*t*(3-2*t);
        double angle=(shot==0?-.95+1.54*e:shot==1?.76-.38*e:shot==2?.27-.27*e:0);
        double cy=shot==0?7.4-3.6*e:shot==1?4.7+6*e:5.7;
        double aim=shot==1?2.45+4.4*e:4.15;
        double distance=shot==1?11:shot==2?23+4*e:25;
        sweep=-1+2*e;
        Vec origin{distance*sin(angle),cy,distance*cos(angle)},dir=(Vec{0,aim,0}-origin).norm();
        Vec r{cos(angle),0,-sin(angle)},up{dir.y*sin(angle),sqrt(1-sq(dir.y)),dir.y*cos(angle)};
        #pragma omp parallel for schedule(dynamic,4)
        for(int y=0;y<height;y++)for(int x=0;x<width;x++){
            Vec sum{};
            for(int j=0;j<samples;j++){
                double dx=(x+(j+.5)/samples-width*.5)/height,dy=(height*.5-y-fmod((j+.5)*.618034,1.))/height;
                Vec d=(dir+(r*dx+up*dy)*(shot==1?.316:.43)).norm();

                double vignette=exp(-sq((dx+.17-.33*sweep)*1.6)-sq((dy+.08)*2.1));
                Vec back=Vec{.001,.005,.021}+Vec{.064,.245,.47}*vignette+
                    ice*(.45*band(dy-.18*dx-.2*sweep+.16,.094)*vignette);
                sum=sum+ray(origin,d,0,0,1,back);
            }
            int off=(y*width+x)*3;
            for(double c:{sum.x,sum.y,sum.z}){
                c=1.07*c/samples;
                double mapped=c*(2.51*c+.03)/(c*(2.43*c+.59)+.14);
                data[off++]=round(255*pow(soft(mapped),.4545));
            }
        }
        if(fwrite(data.data(),1,data.size(),stdout)!=data.size())return 3;
    }
}
