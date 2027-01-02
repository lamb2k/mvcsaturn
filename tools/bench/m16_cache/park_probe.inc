// Private Ymir probe for the verified Trial 4 image only. The harness
// supplies ADAPTER60 as assembled park_read.s bytes and LDCHK as the
// original ISO. Insert before the slave trace dispatch. One run per process.
// The host models preload and lookup. Only the data transfer runs on SH-2.
        if(id=='S'&&js.n>0&&(pc==0x6010c20||pc==0x27862de||pc==0x6026b84||pc==0x27862e2)){
            static const bool enabled=std::getenv("PRE60")&&std::string(std::getenv("PRE60"))=="on";
            static bool started=false,entered=false;
            static int pending=-1;
            static const uint32 fn=0x06026b84;
            static const unsigned sectors[]={3916,4316,4328,4356,4368,4484,4488,4528,4900,5416,5420,5424,5552,5604,6068,6116,6836,6880,6884,6896,7048,7056,7064,8096,8220,8236,8240,8244,8248,8524,8868,8900};
            static const unsigned char adapter[]={ADAPTER60};
            static std::vector<unsigned char> bank;
            auto &r=*ldc.r;auto &bus=r.sat->mainBus;auto &p=cpu->GetProbe();
            static OutLog report60(r.out/"park60.tsv");
            auto word=[&](uint32 a){return bus.Peek<uint32>(a);};
            auto data=[&](const unsigned char *v){return uint32((uint32(v[0])<<24)|(v[1]<<16)|(v[2]<<8)|v[3]);};
            auto checkedAt=[&](unsigned line,bool ok){if(!ok)throw std::runtime_error("park60 check "+std::to_string(line)+" pc "+std::to_string(pc)+" "+std::to_string(js.n)+" "+std::to_string(pending)+" "+std::to_string(p.R(0)));};
            static bool loaded=false;
            if(!started){
                checkedAt(__LINE__,pc==0x6010c20&&js.n==1&&sizeof(adapter)==144);
                started=true;
                report60<<r.frames<<" "<<js.n<<" init "<<enabled<<char(10);
                if(enabled){
                    checkedAt(__LINE__,word(0x6005250)==0x2f862f96&&word(0x6005188)==0xd205d106&&word(0x6005368)==0x60065c6);
                    for(unsigned j=0;j<sizeof(adapter);j+=4){
                        checkedAt(__LINE__,word(fn+j)==0);bus.Poke<uint32>(fn+j,data(adapter+j));
                        checkedAt(__LINE__,word(fn+j)==data(adapter+j));
                    }
                }
            }
            if(enabled&&!loaded&&(pc==0x6010c20 || pc==0x27862de)){
                auto &cd=r.sat->CDBlock;
                auto st=std::make_unique<ymir::savestate::CDBlockSaveState>();
                cd.SaveState(*st);
                if(!cd.ValidateState(*st))throw std::runtime_error("park62 invalid original CD state");
                checkedAt(__LINE__,st->reservedBuffers==0);
                size_t pos=0;
                for(auto &b:st->buffers)if(b.partitionIndex!=255){checkedAt(__LINE__,b.partitionIndex==0);pos++;}
                std::cout<<"PARK62 queue "<<r.frames<<" occupied "<<pos<<std::endl;
                if(pos+128<=200){
                    std::move_backward(st->buffers.begin()+pos,st->buffers.end()-128,st->buffers.end());
                    std::ifstream stream(std::string(std::getenv("LDCHK")),std::ios::binary);
                    bank.resize(32*8192);
                    for(int i=0;i<32;i++){
                        stream.seekg((46220+sectors[i])*2048);
                        stream.read(reinterpret_cast<char*>(&bank[8192*i]),8192);
                        checkedAt(__LINE__,stream.good());
                        for(int h=0;h<4;h++){
                            auto &b=st->buffers[pos++];b={};b.partitionIndex=1;
                            b.frameAddress=150+46220+sectors[i]+h;b.size=2048;b.data[15]=1;
                            std::copy_n(&bank[i*8192+h*2048],2048,b.data.begin()+16);
                        }
                    }
                    checkedAt(__LINE__,cd.ValidateState(*st));cd.LoadState(*st);
                    loaded=true;
                }
            }
            if(enabled&&pc==0x27862de){
                checkedAt(__LINE__,p.R(0)==0x28db08&&p.R(5)==0x2ee4f8&&p.R(6)==4&&pending==-1&&!entered);
                unsigned sector=p.R(4)<<2;
                bool ready=loaded&&word(0x2ff07c+21*4)>0;
                if(ready)for(int i=0;i<32;i++)if(sector==sectors[i])pending=i;
                report60<<r.frames<<" "<<js.n<<(ready?" ask ":" defer ")<<sector<<" "<<pending<<char(10);
                if(pending>=0){p.R(0)=fn;p.R(7)=pending*4;}
            }
            if(enabled&&pc==fn){
                checkedAt(__LINE__,!entered&&pending>=0&&p.R(7)==4*pending&&p.R(4)==sectors[pending]&&p.PR()==0x27862e2);
                entered=true;
            }
            if(enabled&&pc==0x27862e2&&pending>=0){
                checkedAt(__LINE__,entered&&p.R(0)==0);
                for(unsigned j=0;j<8192;j+=4)checkedAt(__LINE__,word(0x2ee4f8+j)==data(&bank[8192*pending+j]));
                report60<<r.frames<<" "<<js.n<<" copy "<<sectors[pending]<<char(10);
                pending=-1;entered=false;
            }
        }
