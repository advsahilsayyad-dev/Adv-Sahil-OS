package com.ssword.personal;
import java.io.*;
import java.util.*;
import java.util.zip.*;
import javax.xml.parsers.*;
import javax.xml.transform.*;
import javax.xml.transform.dom.DOMSource;
import javax.xml.transform.stream.StreamResult;
import org.w3c.dom.*;
public final class Docx {
    static final String W="http://schemas.openxmlformats.org/wordprocessingml/2006/main";
    static final String XML="http://www.w3.org/XML/1998/namespace";
    static final int LIMIT=64*1024*1024;
    final LinkedHashMap<String,byte[]> entries=new LinkedHashMap<>();
    final Document xml;
    private Docx(LinkedHashMap<String,byte[]> parts) throws Exception {
        entries.putAll(parts);
        byte[] main=entries.get("word/document.xml");
        if(main==null) throw new IOException("Not a supported DOCX document");
        if(entries.containsKey("word/vbaProject.bin") || entries.keySet().stream().anyMatch(n->n.startsWith("_xmlsignatures/"))) throw new IOException("Macro-enabled or signed documents are not editable here");
        DocumentBuilderFactory f=DocumentBuilderFactory.newInstance(); f.setNamespaceAware(true);
        String scan=new String(main,java.nio.charset.StandardCharsets.ISO_8859_1).replace("\u0000", "");
        if(scan.contains("<!DOCTYPE")||scan.contains("<!ENTITY"))throw new IOException("DTD declarations are not supported");
        try{f.setFeature("http://apache.org/xml/features/disallow-doctype-decl",true);}catch(ParserConfigurationException ignored){}
        f.setExpandEntityReferences(false);
        DocumentBuilder builder=f.newDocumentBuilder();builder.setEntityResolver((a,b)->{throw new org.xml.sax.SAXException("External entities are not allowed");});
        xml=builder.parse(new ByteArrayInputStream(main));
        if(!W.equals(xml.getDocumentElement().getNamespaceURI())) throw new IOException("Strict or unknown OOXML format is unsupported");
    }
    public static byte[] read(InputStream in,int limit) throws IOException {
        if(in==null) throw new IOException("No input stream");
        ByteArrayOutputStream out=new ByteArrayOutputStream(); byte[] b=new byte[8192]; int n;
        while((n=in.read(b))!=-1){if(n>limit-out.size()) throw new IOException("File exceeds safe size limit");out.write(b,0,n);}return out.toByteArray();
    }
    public static Docx open(byte[] bytes) throws Exception {
        LinkedHashMap<String,byte[]> parts=new LinkedHashMap<>(); int total=0;
        try(ZipInputStream z=new ZipInputStream(new ByteArrayInputStream(bytes))){ZipEntry e;while((e=z.getNextEntry())!=null){
            if(parts.size()>=4096) throw new IOException("Too many package parts");
            if(parts.containsKey(e.getName())) throw new IOException("Duplicate package part");
            byte[] b=read(z,LIMIT-total);total+=b.length;parts.put(e.getName(),b);z.closeEntry();
        }}return new Docx(parts);
    }
    static boolean is(Node n,String local){return n!=null&&W.equals(n.getNamespaceURI())&&local.equals(n.getLocalName());}
    static Element child(Node n,String local){for(Node c=n.getFirstChild();c!=null;c=c.getNextSibling())if(is(c,local))return (Element)c;return null;}
    static String text(Node n){StringBuilder b=new StringBuilder();if(is(n,"t"))return n.getTextContent();if(is(n,"tab"))return "\t";if(is(n,"br"))return "\n";for(Node c=n.getFirstChild();c!=null;c=c.getNextSibling())b.append(text(c));return b.toString();}
    public List<Element> paragraphs(){List<Element> out=new ArrayList<>();Element body=child(xml.getDocumentElement(),"body"); if(body!=null) collect(body,out);return out;}
    private void collect(Node node,List<Element> out){for(Node c=node.getFirstChild();c!=null;c=c.getNextSibling()){if(is(c,"p"))out.add((Element)c);else if(is(c,"tbl")||is(c,"tr")||is(c,"tc"))collect(c,out);}}
    public String preview(Element p){return text(p);}
    public List<Element> editableRuns(Element p){List<Element> result=new ArrayList<>();
        for(Node c=p.getFirstChild();c!=null;c=c.getNextSibling()) if(c.getNodeType()==Node.ELEMENT_NODE&&!is(c,"pPr")&&!is(c,"r")&&!is(c,"bookmarkStart")&&!is(c,"bookmarkEnd")) return result;
        for(Node c=p.getFirstChild();c!=null;c=c.getNextSibling())if(is(c,"r")){for(Node k=c.getFirstChild();k!=null;k=k.getNextSibling())if(is(k,"fldChar")||is(k,"instrText"))return new ArrayList<>();}
        for(Node c=p.getFirstChild();c!=null;c=c.getNextSibling())if(is(c,"r")){int count=0;boolean safe=true;for(Node k=c.getFirstChild();k!=null;k=k.getNextSibling())if(k.getNodeType()==Node.ELEMENT_NODE){if(is(k,"t"))count++;else if(!is(k,"rPr"))safe=false;}if(safe&&count==1)result.add((Element)c);}return result;
    }
    public String runText(Element r){return child(r,"t").getTextContent();}
    public String runFont(Element r){Element p=child(r,"rPr"),f=p==null?null:child(p,"rFonts");if(f==null)return "";String s=f.getAttributeNS(W,"cs");return s.isEmpty()?f.getAttributeNS(W,"ascii"):s;}
    public void editRun(Element r,String value,String font){
        if(!editableRuns((Element)r.getParentNode()).contains(r))throw new IllegalArgumentException("Protected run");
        if(value.indexOf('\n')>=0||value.indexOf('\r')>=0||value.indexOf('\t')>=0)throw new IllegalArgumentException("Use a single line per run; tabs/newlines are not supported here");
        if(value.codePoints().anyMatch(cp->cp<32 || cp==0xfffe || cp==0xffff || (cp>=0xd800&&cp<=0xdfff)))throw new IllegalArgumentException("Invalid XML text");
        Element t=child(r,"t");t.setTextContent(value);t.setAttributeNS(XML,"xml:space","preserve");
        if(font!=null&&!font.isEmpty()){Element rp=child(r,"rPr");if(rp==null){rp=xml.createElementNS(W,"w:rPr");r.insertBefore(rp,r.getFirstChild());}Element rf=child(rp,"rFonts");if(rf==null){rf=xml.createElementNS(W,"w:rFonts");Element style=child(rp,"rStyle");rp.insertBefore(rf,style==null?rp.getFirstChild():style.getNextSibling());}
            for(String a:new String[]{"asciiTheme","hAnsiTheme","eastAsiaTheme","cstheme","csTheme"})rf.removeAttributeNS(W,a);
            for(String a:new String[]{"ascii","hAnsi","eastAsia","cs"})rf.setAttributeNS(W,"w:"+a,font);
        }
    }
    public void append(String s,String font){Element body=child(xml.getDocumentElement(),"body");Element p=xml.createElementNS(W,"w:p"),r=xml.createElementNS(W,"w:r"),t=xml.createElementNS(W,"w:t");r.appendChild(t);p.appendChild(r);body.insertBefore(p,child(body,"sectPr"));editRun(r,s,font);}
    public byte[] save() throws Exception {
        ByteArrayOutputStream main=new ByteArrayOutputStream();Transformer tr=TransformerFactory.newInstance().newTransformer();tr.setOutputProperty(OutputKeys.ENCODING,"UTF-8");tr.transform(new DOMSource(xml),new StreamResult(main));
        ByteArrayOutputStream out=new ByteArrayOutputStream();try(ZipOutputStream z=new ZipOutputStream(out)){for(Map.Entry<String,byte[]> e:entries.entrySet()){z.putNextEntry(new ZipEntry(e.getKey()));z.write(e.getKey().equals("word/document.xml")?main.toByteArray():e.getValue());z.closeEntry();}}return out.toByteArray();
    }
    public static Docx blank() throws Exception {
        LinkedHashMap<String,byte[]> p=new LinkedHashMap<>();put(p,"[Content_Types].xml","<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\"><Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/><Default Extension=\"xml\" ContentType=\"application/xml\"/><Override PartName=\"/word/document.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"/></Types>");
        put(p,"_rels/.rels","<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"word/document.xml\"/></Relationships>");
        put(p,"word/document.xml","<w:document xmlns:w=\""+W+"\"><w:body><w:sectPr><w:pgSz w:w=\"11906\" w:h=\"16838\"/><w:pgMar w:top=\"1440\" w:right=\"1440\" w:bottom=\"1440\" w:left=\"1440\"/></w:sectPr></w:body></w:document>");return new Docx(p);
    }
    static void put(Map<String,byte[]> p,String n,String s){p.put(n,s.getBytes(java.nio.charset.StandardCharsets.UTF_8));}
}
