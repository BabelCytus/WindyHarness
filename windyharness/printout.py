"""可选的 A4 导出。只使用本机已有的 ReportLab；没有依赖时可打印离线 HTML。"""
from io import BytesIO
import re
from itertools import groupby

from .reports import clean, highlights, sections
from .store import digest, read, require


def render(data, font=None):
    try:
        from reportlab.lib.colors import HexColor
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        from reportlab.pdfbase.ttfonts import TTFont, TTFError
        from reportlab.pdfgen.canvas import Canvas
    except ImportError:
        raise ValueError("此解释器没有 ReportLab。请用 report --format html，在浏览器内打印为 PDF。") from None
    chinese = "STSong-Light"
    if font:
        require(font.suffix.lower() == ".ttf", "请提供可嵌入的本地中文 .ttf 字体")
        raw = read(font.absolute(),64*1024**2)
        chinese = "WH-"+digest(raw)[:16]
        try:
            pdfmetrics.registerFont(TTFont(chinese,BytesIO(raw)))
        except (TTFError,ValueError,TypeError,IndexError):
            raise ValueError("无法嵌入该字体，请检查授权与格式，或改用 HTML 打印。") from None
    else:
        pdfmetrics.registerFont(UnicodeCIDFont(chinese))
    target = BytesIO()
    doc = Canvas(target,pagesize=A4,lang="zh-CN")
    doc.setTitle("WindyHarness · "+data["day"])
    doc.setAuthor("WindyHarness")
    doc.setCreator("WindyHarness "+data["release"])
    width,height = A4
    left,right,bottom = 42,width-42,55
    divider = 202
    ink, muted, teal, rule = "#10353B","#42646A","#006B60","#D3E3DF"
    pen = 0

    def face(c):
        if ord(c) <= 255:
            return "Helvetica"
        if font:
            require(ord(c) in pdfmetrics.getFont(chinese).face.charWidths,
                    "字体缺少字形 U+%04X。请换用完整字体或打印 HTML。" % ord(c))
        else:
            require(ord(c) <= 65535, "请改用可覆盖此字符的本地字体或打印 HTML。")
        return chinese

    def label(x,y,text,size=10,color=ink):
        doc.setFillColor(HexColor(color))
        for name, chars in groupby(clean(text),face):
            part = "".join(chars)
            doc.setFont(name,size)
            doc.drawString(x,y,part)
            x += pdfmetrics.stringWidth(part,name,size)

    def wrap(text,maxwidth,size):
        lines,line,current = [],"",0
        for chunk in re.findall(r"[A-Za-z0-9_.,%:/+@-]+|.",clean(text)):
            widths = [pdfmetrics.stringWidth(c,face(c),size) for c in chunk]
            if line and current+sum(widths) > maxwidth:
                lines.append(line)
                line,current = "",0
            for c,w in zip(chunk,widths):
                if current+w > maxwidth:
                    lines.append(line)
                    line,current = "",0
                current += w
                line += c
        return lines+[line]

    def line(y):
        doc.setStrokeColor(HexColor(rule))
        doc.setLineWidth(.6)
        doc.line(left,y,right,y)

    def begin():
        nonlocal pen
        page = doc.getPageNumber()
        label(left,height-43,"WindyHarness   /   "+data["release"],11,teal)
        label(right-138,height-43,"LOCAL     /     "+data["day"],9,muted)
        line(height-54)
        line(44)
        label(left,28,"私人研究报告   /   "+data["generated"],9,muted)
        label(right-31,28,"%02d" % page,10,teal)
        pen = height-81
        if page == 1:
            label(left,pen,"研究报告",20)
            label(left+104,pen,data["day"],12,muted)
            pen -= 17
            doc.setFillColor(HexColor("#E6F5EF"))
            doc.roundRect(left,pen-59,right-left,59,8,stroke=0,fill=1)
            for n,(name,count) in enumerate(highlights(data)):
                x = left+16+(right-left)*n/4
                label(x,pen-19,name,9,muted)
                label(x,pen-44,count,17,teal)
            pen -= 75

    def heading(title,cont=False):
        nonlocal pen
        label(left,pen-13,title+(" · 续" if cont else ""),12,teal)
        pen -= 24
        line(pen)

    begin()
    for n,(name,rows) in enumerate(sections(data),1):
        title = f"{n:02}   /   "+name
        if pen < bottom+68:
            doc.showPage()
            begin()
        heading(title)
        for k,v in rows:
            size = 9.25 if len(str(v)) >= 64 else 10
            values = wrap(v,right-divider-3,size)
            labels = wrap(k,divider-left-9,9.25)
            if pen < bottom + min(7,max(len(labels),len(values)))*14+10:
                doc.showPage()
                begin()
                heading(title,True)
            pen -= 5
            for i in range(max(len(labels),len(values))):
                if pen < bottom+15:
                    doc.showPage()
                    begin()
                    heading(title,True)
                    pen -= 5
                if i < len(labels):
                    label(left,pen-10,labels[i],9.25,muted)
                if i < len(values):
                    label(divider,pen-10,values[i],size)
                pen -= 14
            pen -= 5
            line(pen)
        pen -= 13
    doc.save()
    return target.getvalue()
