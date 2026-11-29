// Isolated 45-dimensional archived inputs. No disk access during a timed block.
#include "utils/Helper.h"
#include <Eigen/Dense>
#include <array>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <vector>

using Eigen::MatrixXf;
using Eigen::VectorXf;
namespace fs=std::filesystem;
VectorXf euroc_qr(const MatrixXf&, const MatrixXf&, const VectorXf&);
struct Inputs { MatrixXf h,u; VectorXf r; };
MatrixXf read(const fs::path& p,int rows,int cols) {
  std::ifstream in(p);
  MatrixXf x(rows,cols);
  for(int i=0;i<rows;i++) for(int j=0;j<cols;j++)
    if(!(in>>x(i,j))) throw std::runtime_error("invalid matrix: "+p.string());
  float extra; if(in>>extra) throw std::runtime_error("wrong shape: "+p.string());
  return x;
}
VectorXf original(const Inputs& v) {
  int n=v.r.size();
  MatrixXf uht=MatrixXf::Zero(n,n), s=MatrixXf::Zero(n,n);
  ov_srvins::triangular_matrix_multiplier_UU(v.u,v.h.transpose(),uht);
  ov_srvins::triangular_matrix_multiplier_LLT(uht.transpose(),s);
  s.diagonal().array()+=1.0f;
  return v.u.transpose()*(v.u*(v.h.transpose().triangularView<Eigen::Upper>()*s.llt().solve(v.r)));
}
VectorXf qr(const Inputs& v) {
  const MatrixXf h=v.h.triangularView<Eigen::Lower>();
  return euroc_qr(h,v.u,v.r);
}
VectorXf cholesky64(const Inputs& v) {
  const Eigen::MatrixXd u=v.u.cast<double>();
  const Eigen::MatrixXd a=v.h.cast<double>()*u.transpose();
  Eigen::MatrixXd s=a*a.transpose();
  s.diagonal().array()+=1.0;
  Eigen::LLT<Eigen::MatrixXd> llt(s);
  if(llt.info()!=Eigen::Success)throw std::runtime_error("FP64 LLT failed");
  const Eigen::VectorXd z=llt.solve(v.r.cast<double>());
  return (u.transpose()*(a.transpose()*z)).cast<float>();
}
int main(int argc,char** argv) {try{
  if(argc!=2) throw std::runtime_error("usage: frozen ACCURACY_RUNS");
  std::ofstream out("frozen.csv");out<<"sequence,block,method,calls,ns_per_call,relative_to_saved,exact_components\n"<<std::setprecision(17);
  const std::array<VectorXf(*)(const Inputs&),3> funcs={original,qr,cholesky64};
  const std::array<const char*,3> names={"LLT32","QR64","LLT64"};
  const std::array<std::array<int,3>,6> orders={{{0,1,2},{2,1,0},{1,2,0},{0,2,1},{2,0,1},{1,0,2}}};
  volatile float sink=0;
  for(std::string seq:{"V1_01_easy","V1_02_medium","V1_03_difficult"}) {
    auto base=fs::path(argv[1])/(seq+"-baseline");
    auto cand=fs::path(argv[1])/(seq+"-qr");
    Inputs v{read(base/"H.txt",45,45),read(base/"U.txt",45,45),read(base/"r.txt",45,1)};
    for(int block=-6;block<24;block++) for(int method:orders[(block+6)%6]) {
      VectorXf result; auto tic=std::chrono::steady_clock::now();
      constexpr int calls=32;
      for(int k=0;k<calls;k++){
        result=funcs[method](v);sink+=result[k%45];
      }
      auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now()-tic).count();
      if(block<0)continue;
      VectorXf ref=read((method==0?base:cand)/"dx.txt",45,1);
      double dev=(result-ref).cast<double>().norm()/ref.cast<double>().norm();
      out<<seq<<','<<block<<','<<names[method]<<','<<calls<<','<<double(ns)/calls<<','<<dev<<','<<(ref.array()==result.array()).count()<<'\n';
    }
  }
  return std::isfinite(sink)?0:2;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}

