#include <cmath>
#include <algorithm>
#include <vector>
#include <cstdint>
// Orthographic macro lens. Units are screen pixels at the turntable centre.
// All vertices of a dish share one rigid transform, including the raised filling.
struct P {float x,y,z,u,v,nx,ny,nz;};
struct F {float x,y,d,u,v,relight;};
constexpr int W=1920,H=668;
inline void tri(const F&a,const F&b,const F&c,float*__restrict depth,float*__restrict U,float*__restrict V,float*__restrict L){
 const float x1=b.x-a.x,y1=b.y-a.y,x2=c.x-a.x,y2=c.y-a.y;
 float den=x1*y2-y1*x2;
 if(fabsf(den)<1.e-8)return;
 const float inv=1.f/den;
 int l=std::max(0,(int)ceilf(std::min({a.x,b.x,c.x})));
 int r=std::min(W-1,(int)floorf(std::max({a.x,b.x,c.x})));
 int up=std::max(0,(int)ceilf(std::min({a.y,b.y,c.y})));
 int dn=std::min(H-1,(int)floorf(std::max({a.y,b.y,c.y})));
 for(int y=up;y<=dn;y++){
  float yy=y-a.y;
  for(int x=l;x<=r;x++){
   float xx=x-a.x,t=(xx*y2-yy*x2)*inv,s=(yy*x1-xx*y1)*inv;
   if(t<-.00005f||s<-.00005f||s+t>1.00005f)continue;
   int i=y*W+x;float w=1-t-s,z=w*a.d+t*b.d+s*c.d;
   if(z<depth[i])continue;
   depth[i]=z;
   U[i]=w*a.u+t*b.u+s*c.u;
   V[i]=w*a.v+t*b.v+s*c.v;
   L[i]=w*a.relight+t*b.relight+s*c.relight;
  }
 }
}
extern "C" void draw(const P* pts,int rows,int cols,float azimuth,float elev,float scale,float centre,float y0,float*U,float*V,float*L){
 float ca=cosf(azimuth),sa=sinf(azimuth),s=sinf(elev),c=cosf(elev);
 std::vector<float> zbuf(W*H,-1.e7);
 std::vector<F> verts(rows*cols);
 for(int i=0;i<rows*cols;i++){
  const P& v=pts[i]; float x=v.x*ca+v.z*sa, z=v.z*ca-v.x*sa;
  float nx=ca*v.nx+sa*v.nz,nz=ca*v.nz-sa*v.nx;
  float bright=std::clamp(-.53f*(nx-v.nx)-.49f*(nz-v.nz),-.08f,.08f);
  float light=1.f+.50f*bright;
  verts[i]={(x+centre-960)*scale+960,(y0-s*z-c*v.y-515)*scale+515-412, v.y*s-z*c,v.u,v.v,light};
 }
 for(int j=0;j<rows-1;j++){
  for(int i=0;i<cols-1;i++){
   auto p=verts.data()+j*cols+i;
   tri(p[0],p[1],p[cols],zbuf.data(),U,V,L);
   tri(p[cols],p[1],p[cols+1],zbuf.data(),U,V,L);
  }
 }
}
