// Private Ymir benchmark only. Insert in the master instruction trace after
// masking pc, before the instruction executes. Preserve the original pick,
// keep, drive, voice and presentation recorders. The guard costs no guest time.
        if(id=='M' && pc==0x60145d4 && js.n>0){
            auto &p=cpu->GetProbe();
            if(p.R(4)==14 && p.PR()==0x6016992){
                auto &r=*ldc.r;
                static const bool enabled=std::getenv("DEMAND57")&&std::string(std::getenv("DEMAND57"))=="on";
                static OutLog report57(r.out/"demand57.tsv");
                if(p.R(0)!=14 || p.R(6)!=0 || p.R(5)!=753 ||
                   r.sat->mainBus.Peek<uint16>(0x60145d2)!=0x061c ||
                   r.sat->mainBus.Peek<uint16>(0x601698e)!=0x430b)
                    throw std::runtime_error("unexpected picker");
                report57<<r.frames<<" "<<js.n<<" "<<p.R(4)<<" "<<p.R(5)<<" "<<p.R(6)<<" "<<enabled<<char(10);
                if(enabled)p.R(6)=1;
            }
        }
