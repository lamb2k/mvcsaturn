        if(id=='M'&&js.n&&(pc==0x601716c||pc==0x6015c14||pc==0x24d2214||pc==0x6015690)){
            auto &r=*ldc.r;auto &p=cpu->GetProbe();auto &bus=r.sat->mainBus;
            static OutLog gl(r.out/"gran67.tsv");
            static uint32 start=0,addr=0,size=0,caller=0;
            static unsigned char seen[65536]={};
            static uint32 counts=0;
            auto word=[&](uint32 a){return bus.Peek<uint32>(a);};
            if(pc==0x6015690){
                unsigned a=p.R(4)&0x3fffff,n=p.R(5),k=a>>6;
                unsigned mask=(n>64?4:((a&63)+n>64?2:1));
                if(!(seen[k]&mask)){
                    seen[k]|=mask;
                    gl<<r.frames<<" "<<js.n<<" key "<<a<<" "<<n<<" "<<p.PR()<<char(10);
                }
            }else if(pc==0x601716c){
                start=r.frames;addr=p.R(4)&0x3fffff;size=p.R(5);caller=p.PR();
            }else if(pc==0x6015c14){
                gl<<r.frames<<" "<<js.n<<" fill "<<p.R(4)<<" "<<p.R(5)<<" "<<p.R(6)<<" "<<p.R(7)<<" "<<p.PR()<<" "<<start<<" "<<addr<<" "<<size<<" "<<caller<<" "<<word(0x60dfd60)<<" "<<word(0x60dfd64)<<" "<<word(0x60dfd5c)<<" "<<word(0x60dfd48)<<" "<<word(0x60dfd58)<<" "<<word(0x60dfd54)<<" "<<word(0x60dfcb8)<<" "<<++counts<<char(10);
            }else{
                gl<<r.frames<<" "<<js.n<<" enter "<<word(0x60dfd48)<<" "<<word(0x60dfd58)<<" "<<word(0x60dfd54)<<" "<<word(0x60dfd60)<<" "<<word(0x60dfd64)<<char(10);
            }
        }
