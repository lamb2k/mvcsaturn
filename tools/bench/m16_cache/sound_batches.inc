        if(id=='S' && pc==0x249a7d8){
            auto &r=*ldc.r;auto &bus=r.sat->mainBus;auto &p=cpu->GetProbe();
            auto w=[&](unsigned a){return unsigned(bus.Peek<uint32>(a));};
            if(w(0x2497d58)==3 && p.R(12)==2){
                static OutLog log(r.out/"plan97.tsv");
                auto u=[&](unsigned a){return unsigned(bus.Peek<uint8>(a));};
                if(w(pc-4)!=0xec02ec0a || w(pc)!=0xd186e600 || u(0x2ff2aa)!=5 || w(0x2497d58+8)!=1)
                    throw std::runtime_error("plan size check");
                const unsigned cap=js.n?8:2;
                log<<r.frames<<" "<<js.n<<" "<<u(0x2ff2a9)<<" "<<p.R(12)<<" "<<cap<<std::endl;
                p.R(12)=cap;
            }
        }
