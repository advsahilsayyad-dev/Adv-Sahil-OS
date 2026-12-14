package com.ssword.personal;
import java.io.*;
import java.nio.*;
import java.nio.charset.*;
public final class FontName {
    public static String family(byte[] a) throws IOException {
        try { ByteBuffer b=ByteBuffer.wrap(a).order(ByteOrder.BIG_ENDIAN);int magic=b.getInt();if(magic!=0x00010000&&magic!=0x4f54544f&&magic!=0x74727565)throw new IOException("Choose a single-face TTF or OTF font");int n=b.getShort()&65535;int off=-1,len=0;
            for(int i=0;i<n;i++){int pos=12+16*i;if(b.getInt(pos)==0x6e616d65){off=b.getInt(pos+8);len=b.getInt(pos+12);break;}}
            if(off<0||len<6||off>a.length-len)throw new IOException("Missing name table");int count=b.getShort(off+2)&65535,base=b.getShort(off+4)&65535;String best=null;int rank=-1;
            for(int i=0;i<count;i++){int p=off+6+12*i;if(p>off+len-12)break;int platform=b.getShort(p)&65535,lang=b.getShort(p+4)&65535,id=b.getShort(p+6)&65535,l=b.getShort(p+8)&65535,o=b.getShort(p+10)&65535;if(id!=1&&id!=16)continue;if(base+o+l>len)continue;int score=(id==16?10:0)+(platform==3||platform==0?4:0)+(lang==0x409?2:0);if(score<=rank)continue;String s=new String(a,off+base+o,l,platform==3||platform==0?StandardCharsets.UTF_16BE:StandardCharsets.ISO_8859_1).trim();if(!s.isEmpty()&&!s.codePoints().anyMatch(c->c<32)){best=s;rank=score;}}
            if(best==null)throw new IOException("Font family not found");return best;
        }catch(IndexOutOfBoundsException|BufferUnderflowException e){throw new IOException("Invalid font",e);}
    }
}
