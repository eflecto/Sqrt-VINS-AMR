  const bool nav_refine_ok=refine_gravity(A,b,x_init,x_refined);
  if (nav_hong_active()) {
    nav_hong::Observation o;
    o.t=latest_cam_time; o.window=params_.init_window_time;
    o.oldest=oldest_camera_time; o.refine_ok=nav_refine_ok;
    const auto& cpi=map_camera_cpi_I0toIi.at(*map_camera_times.rbegin());
    o.dt=cpi->DT;
    for(int i=0;i<3;++i) {
      o.v[i]=nav_refine_ok?x_refined(i):x_init(i);
      o.g[i]=nav_refine_ok?x_refined(i+3):x_init(i+3);
      o.beta[i]=cpi->beta_tau(i);
      for(int j=0;j<3;++j)o.rotation[3*i+j]=cpi->R_k2tau(i,j);
    }
    for(int i=0;i<6;++i) for(int j=i;j<6;++j)o.A[6*i+j]=A(i,j);
    static bool selected=false;
    bool accept=nav_hong_observe(&o);
    if (!selected) {
      static double last=-1; static std::vector<nav_hong::Features> observations;
      if(last!=o.t) {observations.clear(); last=o.t;}
      observations.push_back(nav_hong::extract(o));
      auto score=nav_hong::evaluate(observations).back();
      std::cout<<std::setprecision(17)<<"HONG_OBS "<<o.t<<" "<<o.window<<" "<<o.oldest<<" "<<score.reason<<" "<<score.supporting_windows<<" "<<score.max_velocity_disagreement<<" "<<score.max_gravity_angle_deg<<" "<<score.max_inverse_information<<" "<<observations.back().reason<<std::endl;
      if(accept)selected=true;
    }
    if(!accept)return false;
  }