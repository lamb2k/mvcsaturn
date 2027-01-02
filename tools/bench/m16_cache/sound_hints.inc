        if(id=='M' && ldc.r->frames==6803 && !js.n){
            static bool applied=false;
            if(!applied){
                auto &r=*ldc.r;auto &bus=r.sat->mainBus;
                auto h=[&](unsigned a){return unsigned(bus.Peek<uint16>(a));};
                auto w=[&](unsigned a){return unsigned(bus.Peek<uint32>(a));};
                auto u=[&](unsigned a){return unsigned(bus.Peek<uint8>(a));};
                static OutLog log(r.out/"aliases96.tsv");
                constexpr unsigned table=0x5a78000, map=table+0x4442;
                auto check=[&](bool ok){if(!ok) throw std::runtime_error("sound plan check "+std::to_string(r.frames));};
                log<<r.frames<<" "<<js.n<<" "<<u(0x6019ae8)<<" "<<w(0x2ff59c)<<" "<<w(table)<<" "<<w(0x2497d58)<<std::endl;
                log<<w(0x2497d58+4)<<" "<<w(0x2497d58+8)<<std::endl;
                check(w(table)==0x4d564134&&h(table+6)==647&&h(table+16)==9422);
                check((w(0x2ff59c)&0x7ffffff)==map && w(0x2497d58)==2 && w(0x2497d58+4)==2);
                for(unsigned i=0;i<3;i++){
                    const unsigned srcidx=i==0?12:i==1?6:2;
                    const unsigned mask=h(map+srcidx), to=map+36+2*i;
                    check(mask==((srcidx>>1)<<8|255)&&h(to)==65535);
                    bus.Poke<uint16>(to,mask);
                    log<<36+2*i<<" "<<srcidx<<" "<<h(to)<<std::endl;
                    check(h(to)==mask);
                }
                applied=true;
            }
        }
