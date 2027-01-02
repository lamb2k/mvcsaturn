        // Trial 4 slow-model probe, after the roster changes to 18/36/38/40.
        // Keep common-file reads, demand loads and the music path unchanged.
        if(id=='S' && pc==0x249a7d8){
            auto &r=*ldc.r;auto &bus=r.sat->mainBus;auto &p=cpu->GetProbe();
            auto w=[&](unsigned a){return unsigned(bus.Peek<uint32>(a));};
            if(w(0x2497d58)==3 && p.R(12)==2){
                static OutLog log(r.out/"plan217.tsv");
                auto u=[&](unsigned a){return unsigned(bus.Peek<uint8>(a));};
                if(w(pc-4)!=0xec02ec0a || w(pc)!=0xd186e600 ||
                   u(0x2ff2aa)!=2 || w(0x2497d58+8)!=1)
                    throw std::runtime_error("unexpected plan 217");
                const unsigned index=u(0x2ff2a9);
                const unsigned cap=js.n && index==1 ? 8 : 2;
                log<<r.frames<<" "<<js.n<<" "<<index<<" "<<p.R(12)<<" "<<cap<<std::endl;
                p.R(12)=cap;
            }
        }
