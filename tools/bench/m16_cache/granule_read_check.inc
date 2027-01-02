        if(id=='M'&&js.n&&pc==0x24d234c){
            auto &r=*ldc.r;auto &bus=r.sat->mainBus;
            auto word=[&](uint32 a){return bus.Peek<uint32>(a);};
            if(word(0x60dfd48)==51&&word(0x60dfd5c)==0){
                unsigned count=0,lost=0,wrong=0,checked=0;
                auto u16at=[&](size_t a){return unsigned(ldc.im.at(a))*256+ldc.im.at(a+1);};
                for(unsigned off:{991u,194u,458u,880u}){
                    size_t base=(36751+off)*2048;
                    unsigned size=u16at(base),head=u16at(base+6);
                    for(unsigned i=0;i<size;i++){
                        unsigned key=u16at(base+8+i*2);
                        unsigned ti=bus.Peek<uint16>(0x60e9cc8+(key/64)*2);
                        count++;
                        if(!ti||ti>320){lost++;continue;}
                        unsigned slot=bus.Peek<uint16>(0x27ac000+128*(ti-1)+(key%64)*2);
                        if(!slot||slot*64>word(0x60dfd60)){lost++;continue;}
                        unsigned addr=0x27b6000+(slot-1)*64;
                        for(unsigned j=0;j<64;j+=2)if(bus.Peek<uint16>(addr+j)!=u16at(base+head+i*64+j))wrong++;
                        checked++;
                    }
                }
                static OutLog mapcheck(r.out/"map68.tsv");
                mapcheck<<r.frames<<" "<<js.n<<" "<<count<<" "<<checked<<" "<<lost<<" "<<wrong<<" "<<word(0x60dfd64)<<char(10);
                std::cout<<"MAP68 "<<r.frames<<" "<<js.n<<" count "<<count<<" checked "<<checked<<" lost "<<lost<<" wrong "<<wrong<<" tables "<<word(0x60dfd64)<<std::endl;
            }
        }
        static uint32 return68=0;
        if(id=='M'&&js.n&&(pc==0x6015690||pc==return68)){
            auto &r=*ldc.r;auto &p=cpu->GetProbe();
            struct Key68{uint32 ret,sp,address,bytes;};
            static std::vector<Key68> stack68;
            static OutLog reads68(r.out/"reads68.tsv");
            if(pc==return68&&!stack68.empty()&&p.R(15)==stack68.back().sp){
                auto request=stack68.back();stack68.pop_back();
                return68=stack68.empty()?0:stack68.back().ret;
                uint32 result=p.R(0)&0x7ffffff;
                if(result>=0x27ebc00&&result<0x27f3900){
                    if(!request.bytes||request.bytes>64||result+request.bytes>0x27f3900)throw std::runtime_error("stage read length");
                    for(unsigned j=0;j<request.bytes;j++){
                        unsigned a=(request.address+j)&0x3fffff;
                        size_t from=(46220+(a>>12)*3)*2048+(a&4095);
                        if(r.sat->mainBus.Peek<uint8>(result+j)!=ldc.im.at(from))throw std::runtime_error("stage read differs");
                    }
                    reads68<<r.frames<<" "<<js.n<<" "<<request.address<<" "<<request.bytes<<" "<<result<<char(10);
                }
            }
            if(pc==0x6015690){
                return68=p.PR()&0x7ffffff;
                stack68.push_back({return68,p.R(15),p.R(4)&0x3fffff,p.R(5)});
                if(stack68.size()>32)throw std::runtime_error("granule call nesting");
            }
        }
