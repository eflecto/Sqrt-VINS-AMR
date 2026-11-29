#include <Eigen/Dense>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <stdexcept>
using Eigen::MatrixXf;
using Eigen::VectorXf;

VectorXf euroc_qr(const MatrixXf& h, const MatrixXf& u, const VectorXf& r) {
  Eigen::MatrixXd system(2*h.rows(), h.cols());
  system.topRows(h.rows()).noalias() = h.cast<double>() * u.transpose().cast<double>();
  system.bottomRows(h.rows()).setIdentity();
  Eigen::VectorXd rhs = Eigen::VectorXd::Zero(system.rows());
  rhs.head(r.size()) = r.cast<double>();
  Eigen::VectorXd y = system.householderQr().solve(rhs);
  return (u.transpose().cast<double>() * y).cast<float>();
}

void euroc_audit(const MatrixXf& h,const MatrixXf& u,const VectorXf& r,
                 const MatrixXf& s,const VectorXf& dx) {
  static int calls=0;
  std::ofstream("calls.txt",std::ios::app) << ++calls << ' ' << r.size() << ' ' << dx.allFinite() << '\n';
  if(calls!=1) return;
  auto dump=[](const char* name,const MatrixXf& x) {
    std::ofstream out(name);
    if (!out) throw std::runtime_error(name);
    out << std::setprecision(10) << x << '\n';
  };
  dump("H.txt",h); dump("U.txt",u); dump("r.txt",r); dump("dx.txt",dx);
  if(s.size()) {
    dump("S.txt",s);
    std::ofstream("llt_info.txt") << int(s.llt().info()) << '\n';
  }
}

