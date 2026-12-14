package com.ssword.personal;
import java.util.*;
import java.io.*;
import org.w3c.dom.Element;
public class CoreTest {
 public static void main(String[] args)throws Exception{
  Docx d=Docx.blank();d.append("न्यायालयास सविनय अर्ज", "Lohit Devanagari");d.append("Second paragraph",null);
  d.entries.put("word/media/image1.png",new byte[]{1,2,3,4});
  Docx x=Docx.open(d.save());assert x.paragraphs().size()==2;Element r=x.editableRuns(x.paragraphs().get(0)).get(0);assert x.runFont(r).equals("Lohit Devanagari");x.editRun(r," सुधारित अर्ज ","Other font");
  Docx y=Docx.open(x.save());assert y.preview(y.paragraphs().get(0)).equals(" सुधारित अर्ज ");assert y.preview(y.paragraphs().get(1)).equals("Second paragraph");assert Arrays.equals(y.entries.get("word/media/image1.png"),new byte[]{1,2,3,4});assert y.runFont(y.editableRuns(y.paragraphs().get(0)).get(0)).equals("Other font");
  try{y.editRun(y.editableRuns(y.paragraphs().get(0)).get(0),"bad\ntext",null);throw new AssertionError();}catch(IllegalArgumentException expected){}
  try{FontName.family(new byte[]{1,2,3});throw new AssertionError();}catch(IOException expected){}
  System.out.println("PASS: DOCX creation, Marathi round-trip, font metadata, untouched ZIP part, invalid input rejection");
 }
}