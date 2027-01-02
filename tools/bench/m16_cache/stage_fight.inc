        static uint32 ret65=0;
        if(id=='S'&&((ret65&&pc==ret65)||pc==0x601f17e||pc==0x2f04f8||pc==0x27862de||pc==0x6026b84||pc==0x27862e2||pc==0x600f150||pc==0x28db08||pc==0x6010c20)){
            auto &r=*ldc.r;auto &bus=r.sat->mainBus;auto &p=cpu->GetProbe();
            static const unsigned char stage[]={STAGE65};
            static const unsigned char adapter[]={ADAPTER60};
            static const unsigned char lookup[]={LOOKUP65};
            static const unsigned sectors[]={3916,4316,4328,4356,4368,4484,4488,4528,4900,5416,5420,5424,5552,5604,6068,6116,6836,6880,6884,6896,7048,7056,7064,8096,8220,8236,8240,8244,8248,8524,8868,8900};
            static const bool use=std::getenv("USE65")&&std::string(std::getenv("USE65"))=="on";
            static unsigned target=0,phase=0,sector=0;
            static bool init=false,asking=false,entered=false,dispatched=false;
            static int pending=-1;
            static OutLog log(r.out/"stage65.tsv"),report(r.out/"park60.tsv");
            static std::vector<unsigned char> bank;
            auto word=[&](uint32 a){return bus.Peek<uint32>(a);};
            auto data=[&](const unsigned char *v){return uint32((uint32(v[0])<<24)|(v[1]<<16)|(v[2]<<8)|v[3]);};
            auto check=[&](unsigned line,bool ok){if(!ok)throw std::runtime_error("stage65 line "+std::to_string(line)+" pc "+std::to_string(pc)+" step "+std::to_string(js.n)+" phase "+std::to_string(phase)+" r0 "+std::to_string(p.R(0)));};
            auto put=[&](unsigned a,const unsigned char *src,unsigned n){
                check(__LINE__,n%4==0&&n<=12288);
                for(unsigned j=0;j<n;j+=4){
                    if(a!=0x2f04f8)check(__LINE__,word(a+j)==0);
                    bus.Poke<uint32>(a+j,data(src+j));check(__LINE__,word(a+j)==data(src+j));
                }
            };
            auto partition=[&](){
                auto &cd=r.sat->CDBlock;
                auto st=std::make_unique<ymir::savestate::CDBlockSaveState>();
                cd.SaveState(*st);
                check(__LINE__,cd.ValidateState(*st)&&st->cdDeviceConnection==0);
                unsigned pos=0,other=0;
                for(auto &b:st->buffers)if(b.partitionIndex==1){
                    check(__LINE__,pos<128&&b.frameAddress==55542+pos&&b.data[15]==1);
                    check(__LINE__,std::equal(b.data.begin()+16,b.data.begin()+2064,bank.begin()+pos*2048));
                    ++pos;
                }else if(b.partitionIndex!=255){check(__LINE__,b.partitionIndex==0);++other;}
                log<<r.frames<<" "<<js.n<<" held "<<pos<<" "<<other<<" "<<st->reservedBuffers<<char(10);
                check(__LINE__,pos==128&&pos+other+st->reservedBuffers<=200);
            };
            if(pc==0x601f17e&&!js.n&&!phase&&ldc.nm=="MX01.BIN"&&ldc.pos==236){
                check(__LINE__,word(0x6005250)==0x2f862f96&&word(0x6005188)==0xd205d106&&word(0x6005368)==0x60065c6);
                target=p.PR();ret65=target&0x7ffffff;phase=1;
                std::cout<<"STAGE65 closing "<<r.frames<<" "<<target<<std::endl;
                log<<r.frames<<" "<<js.n<<" begin "<<target<<char(10);
                put(0x2f04f8,stage,sizeof(stage));p.PR()=0x202f04f8;
            }else if(pc==0x2f04f8&&phase==1){
                check(__LINE__,!js.n&&p.PR()==0x202f04f8);
                p.PR()=target;phase=2;
            }
            if(pc==ret65&&phase==2){
                std::cout<<"STAGE65 staged "<<r.frames<<" status "<<p.R(0)<<std::endl;
                check(__LINE__,p.R(0)==0&&!js.n);
                log<<r.frames<<" "<<js.n<<" staged "<<target<<char(10);
                std::ifstream stream(std::string(std::getenv("LDCHK")),std::ios::binary);
                bank.resize(32*8192);
                for(unsigned i=0;i<32;i++){
                    stream.seekg((46220+sectors[i])*2048);stream.read(reinterpret_cast<char*>(&bank[i*8192]),8192);
                    check(__LINE__,stream.good());
                }
                partition();phase=3;ret65=0;
            }
            if(js.n&&!init&&(pc==0x6010c20||pc==0x27862de)){
                check(__LINE__,pc==0x6010c20&&js.n==1&&phase==3&&sizeof(adapter)==144&&sizeof(lookup)==112);
                partition();init=true;
                put(0x6026b84,adapter,sizeof(adapter));put(0x600f150,lookup,sizeof(lookup));
                report<<r.frames<<" "<<js.n<<" init "<<use<<char(10);
            }
            if(init&&pc==0x27862de){
                check(__LINE__,!asking&&p.R(0)==0x28db08&&p.R(5)==0x2ee4f8&&p.R(6)==4);
                asking=true;sector=p.R(4)<<2;
                bool ready=use&&word(0x2ff0d0)>0;
                if(ready)for(int i=0;i<32;i++)if(sector==sectors[i])pending=i;
                report<<r.frames<<" "<<js.n<<(ready?" ask ":" defer ")<<sector<<" "<<pending<<char(10);
                if(use)p.R(0)=0x600f150;
            }else if(asking&&pc==0x600f150){
                check(__LINE__,use&&!entered&&p.R(4)==sector&&p.PR()==0x27862e2);entered=true;
            }else if(asking&&(pc==0x28db08||pc==0x6026b84)){
                check(__LINE__,!dispatched&&entered==use&&p.R(4)==sector&&p.PR()==0x27862e2&&p.R(5)==0x2ee4f8&&p.R(6)==4);
                check(__LINE__,pending<0?pc==0x28db08:(pc==0x6026b84&&p.R(7)==4*pending));
                dispatched=true;if(pending>=0)partition();
            }else if(asking&&pc==0x27862e2){
                check(__LINE__,dispatched&&p.R(0)==0);
                if(pending>=0){
                    for(unsigned j=0;j<8192;j+=4)check(__LINE__,word(0x2ee4f8+j)==data(&bank[8192*pending+j]));
                    report<<r.frames<<" "<<js.n<<" copy "<<sector<<char(10);
                }
                asking=entered=dispatched=false;pending=-1;
            }
        }
