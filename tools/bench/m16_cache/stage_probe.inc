        if(id=='S'&&js.n>0&&(pc==0x27862de||pc==0x6026b84||pc==0x27862e2)){
            auto &r=*ldc.r;auto &bus=r.sat->mainBus;auto &p=cpu->GetProbe();
            static OutLog log64(r.out/"stage64.tsv");
            static unsigned phase=0,sector=0,reads=0;
            static const unsigned char adapter[]={ADAPTER60};
            static const unsigned char stage[]={STAGE64};
            auto word=[&](uint32 a){return bus.Peek<uint32>(a);};
            auto data=[&](const unsigned char *v){return uint32((uint32(v[0])<<24)|(v[1]<<16)|(v[2]<<8)|v[3]);};
            auto check=[&](unsigned line,bool ok){if(!ok)throw std::runtime_error("stage64 line "+std::to_string(line)+" pc "+std::to_string(pc)+" step "+std::to_string(js.n)+" phase "+std::to_string(phase)+" r0 "+std::to_string(p.R(0)));};
            auto note=[&](const char *op){
                log64<<r.frames<<" "<<js.n<<" "<<op<<" "<<sector<<" "<<reads<<char(10);
                std::cout<<"STAGE64 "<<r.frames<<" "<<js.n<<" "<<op<<" "<<sector<<" "<<reads<<" "<<p.R(0)<<std::endl;
            };
            auto bytes=[&](unsigned start,unsigned n){
                std::ifstream stream(std::string(std::getenv("LDCHK")),std::ios::binary);
                std::vector<unsigned char> raw(2048*n);
                stream.seekg((46220+start)*2048);
                stream.read(reinterpret_cast<char*>(raw.data()),raw.size());
                check(__LINE__,stream.good());return raw;
            };
            auto cmp=[&](unsigned start){
                auto raw=bytes(start,4);
                for(unsigned j=0;j<8192;j+=4)check(__LINE__,word(0x2ee4f8+j)==data(raw.data()+j));
            };
            auto partition=[&](unsigned n){
                auto &cd=r.sat->CDBlock;
                auto st=std::make_unique<ymir::savestate::CDBlockSaveState>();
                cd.SaveState(*st);
                check(__LINE__,cd.ValidateState(*st)&&st->cdDeviceConnection==0);
                auto raw=bytes(sector,128);unsigned pos=0;
                for(auto &b:st->buffers)if(b.partitionIndex==1){
                    check(__LINE__,pos<n&&b.frameAddress==46370+sector+pos&&b.data[15]==1);
                    check(__LINE__,std::equal(b.data.begin()+16,b.data.begin()+2064,raw.begin()+pos*2048));
                    ++pos;
                }
                check(__LINE__,pos==n);
            };
            if(pc==0x27862de&&(phase==0||phase==2)){
                check(__LINE__,p.R(0)==0x28db08&&p.R(5)==0x2ee4f8&&p.R(6)==4);
                sector=p.R(4)<<2;
                if(phase==2){phase=3;note("ordinary");}
                else if(sector>=3840&&sector<=9044&&!bus.Peek<uint8>(0x60065bc)&&!bus.Peek<uint8>(0x600659a)&&!bus.Peek<uint8>(0x6006584)){
                    check(__LINE__,word(0x6005250)==0x2f862f96&&word(0x6005188)==0xd205d106&&word(0x6005368)==0x60065c6);
                    partition(0);
                    auto put=[&](unsigned a,const unsigned char *src,unsigned n){
                        check(__LINE__,n%4==0&&n<=12288);
                        for(unsigned j=0;j<n;j+=4){
                            if(a==0x6026b84)check(__LINE__,word(a+j)==0);
                            bus.Poke<uint32>(a+j,data(src+j));check(__LINE__,word(a+j)==data(src+j));
                        }
                    };
                    put(0x6026b84,adapter,sizeof(adapter));put(0x2f04f8,stage,sizeof(stage));
                    phase=1;note("start");p.R(0)=0x202f04f8;
                }else note("defer");
            }else if(pc==0x6026b84){
                note("fetch");
                check(__LINE__,phase==1&&reads<2&&p.R(5)==0x2ee4f8&&p.R(6)==4&&p.R(7)==(reads?0:124));
                partition(128);if(reads++)cmp(sector+124);
            }else if(pc==0x27862e2&&(phase==1||phase==3)){
                note(phase==1?"return":"resumed");
                check(__LINE__,reads==2&&p.R(0)==0);cmp(sector);partition(0);++phase;
            }
        }
