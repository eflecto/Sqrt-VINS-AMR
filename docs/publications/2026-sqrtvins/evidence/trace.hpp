#pragma once
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <string>
namespace navtrace {
inline int next(){static int n=0;return n++;}
template<class T> void matrix(int id,const char*name,const T&v){
 const char*d=std::getenv("NAV_MATRIX_TRACE");if(!d||id>10)return;
 std::ofstream f(std::string(d)+"/"+std::to_string(id)+"-"+name+".txt");
 f<<v.rows()<<' '<<v.cols()<<'\n'<<std::setprecision(17);
 for(int r=0;r<v.rows();++r){for(int c=0;c<v.cols();++c)f<<v(r,c)<<' ';f<<'\n';}
}
template<class T>void features(const T&features){
 const char*d=std::getenv("NAV_MATRIX_TRACE");if(!d)return;
 std::ofstream f(std::string(d)+"/selected-observations.csv");
 f<<"order,id,cam,t,u,v,un,vn\n"<<std::setprecision(17);int order=0;
 for(auto&feat:features){for(auto&cam:feat->timestamps){auto k=cam.first;
  for(size_t i=0;i<cam.second.size();++i)f<<order<<','<<feat->featid<<','<<k<<','<<cam.second[i]<<','<<feat->uvs.at(k)[i](0)<<','<<feat->uvs.at(k)[i](1)<<','<<feat->uvs_norm.at(k)[i](0)<<','<<feat->uvs_norm.at(k)[i](1)<<'\n';}++order;}
}
}
