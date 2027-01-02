// Private Ymir insertion probe. Use with demand_pick.inc.
// Applies only to M16 after the first recorded game step.
        if(id=='M' && pc==0x60a5b06 && js.n>0){
            auto &r=*ldc.r;
            auto &p=cpu->GetProbe();
            const auto index=p.R(0);
            if(index>=8||p.R(3)!=0x22497d58||r.sat->mainBus.Peek<uint16>(pc)!=0xd207)
                throw std::runtime_error("queue index");
            static const bool enabled=std::getenv("ORDER58")&&std::string(std::getenv("ORDER58"))=="on";
            static OutLog log58(r.out/"order58.tsv");
            unsigned tail=0;
            log58<<r.frames<<" "<<js.n<<" "<<p.R(4)<<" "<<index;
            for(unsigned i=0;i<8;i++){
                unsigned q=r.sat->mainBus.Peek<uint16>(0x2497d88+2*i);
                if(q!=65535)tail=i+1;
                if((i==index && q!=65535)||q==p.R(4))throw std::runtime_error("queue changed");
                log58<<" "<<q;
            }
            if(enabled&&tail>index&&tail<8)p.R(0)=tail;
            log58<<" "<<p.R(0)<<char(10);
        }
