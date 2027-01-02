        if(id=='M' && js.n && (pc==0x601716c || pc==0x6017370 || pc==0x60170fc)){
            auto &r=*ldc.r;auto &p=cpu->GetProbe();auto &bus=r.sat->mainBus;
            static OutLog l84(r.out/"consumer84.bin",std::ios::binary);
            uint32 sp=p.R(15),a=p.R(4),n=p.R(5),ret=p.PR(),irq=bus.Peek<uint32>(0x60e03f4);
            if(pc==0x6017370){ret=bus.Peek<uint32>(sp+68);a=p.R(8);}
            ret&=0x7ffffff;
            uint32 row[12]={r.frames,js.n,pc,sp,irq,a,n,ret};
            if((ret>=0x6000000 && ret<=0x60ffff0)||(ret>=0x200000 && ret<=0x2ffff0)||(ret>=0x2400000 && ret<=0x27ffff0)){
                for(unsigned j=0;j<4;j++)row[8+j]=(uint32(bus.Peek<uint16>(ret+4*j))<<16)|bus.Peek<uint16>(ret+4*j+2);
            }
            l84.write((char*)row,sizeof(row));
        }
