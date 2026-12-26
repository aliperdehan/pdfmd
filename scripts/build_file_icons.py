#!/usr/bin/env python3
"""Colophon's file icons: every drawing from one source.
    python3 scripts/build_file_icons.py gui/mac/Resources/filetypes/svg
It needs fontTools and Inter ExtraBold (OFL), installed or named with INTER=FILE (.otf, .ttf or the collection Inter.ttc); letters are outlined, so the SVGs need no font. Two drawings for each type: NAME.svg for 64 pixels and up,
NAME-small.svg below. The sheet behind says what a file is for, the mark on the page what one sees in it (docs/design/colophon.md, "File icons").
The .icns files beside the svg folder are made from PNGs of these by `iconutil -c icns NAME.iconset`."""
import sys, math, os, glob
from fontTools.ttLib import TTCollection, TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
PLACES=[os.path.join(d,n) for d in('~/Library/Fonts','/Library/Fonts','~/.local/share/fonts','/usr/share/fonts/**') for n in('Inter-ExtraBold.otf','Inter-ExtraBold.ttf','Inter.ttc')]
def font():
    path=os.environ.get('INTER') or next((p for q in PLACES for p in sorted(glob.glob(os.path.expanduser(q),recursive=True))),None)
    if not path: sys.exit('Inter ExtraBold is not installed: install Inter (rsms.me/inter) or name the file with INTER=FILE')
    faces=TTCollection(path).fonts if path.lower().endswith('.ttc') else [TTFont(path)]
    face=next((f for f in faces if f['name'].getDebugName(4)=='Inter ExtraBold'),None)
    return face or sys.exit(f'no Inter ExtraBold in {path}')
f=font(); GS=f.getGlyphSet(); CM=f.getBestCmap(); U=f['head'].unitsPerEm
GRAD=dict(NAVY=('#4C74C9','#2C4C95'),TEAL=('#67C2C0','#369194'),ROSE=('#E7879C','#BB5472'),RED=('#F0604A','#B72B24'),PAPER=('#FFFFFF','#F2EDE0'),FOLD=('#FFFFFF','#DAD2C0'))
N,T_,R,G,INK,CREAM='#3563B0','#2B8487','#B54A69','#BDB6A8','#3B3B40','#F6F2E8'
STEP=-6.5                      # every sheet behind the page turns by the same step
def glyph(s,x,y,size,fill,mid=False):
    k=size/U; g=[CM[ord(c)] for c in s]; w=sum(GS[n].width for n in g)*k
    if mid: x-=w/2
    d=''
    for n in g:
        p=SVGPathPen(GS,ntos=lambda v:f'{v:.2f}'.rstrip('0').rstrip('.')); GS[n].draw(TransformPen(p,(k,0,0,-k,x,y))); d+=p.getCommands(); x+=GS[n].width*k
    return f'<path d="{d}" fill="{fill}"/>'
def bar(x,y,w,c,h=9): return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h/2}" fill="{c}"/>'
def lines(y,ws,x=78,step=20): return ''.join(bar(x,y+i*step,w,G,8) for i,w in enumerate(ws))
def sheet(c,a): return f'<g transform="rotate({a} 128 220)" filter="url(#s)"><rect x="46" y="22" width="164" height="212" rx="13" fill="url(#{c})"/><rect x="47" y="23" width="162" height="210" rx="12" fill="none" stroke="#fff" stroke-opacity=".45" stroke-width="2"/></g>'
def page(back):
    n=len(back); s=''.join(sheet(c,STEP*(n-i)) for i,c in enumerate(back))
    s+='<g filter="url(#s)"><path d="M59 22H164L210 68V221a13 13 0 0 1 -13 13H59a13 13 0 0 1 -13 -13V35a13 13 0 0 1 13 -13Z" fill="url(#PAPER)"/></g>'
    return s+'<path d="M164 22V57a11 11 0 0 0 11 11H210Z" fill="url(#FOLD)" stroke="#CFC7B6" stroke-width="1.5"/>'
def heading(ch,c,small,size=62,dx=0,big=130,by=176):
    if small: return glyph(ch,128,by,big,c,True)
    return glyph(ch,74+dx,130,size,c)+(bar(134,104,44,c,11) if ch=='@' else bar(124,104,52,c,11))+lines(156,[100,100,62])
def m_md(s): return heading('#',N,s)
def m_tex(s): return heading('\\',N,s,68,4)
def m_typ(s): return heading('=',N,s)
def m_bib(s): return heading('@',T_,s,50,-2,112,168)
def m_csv(s):
    X,Y,W,H=(72,82,112,108) if not s else (66,82,124,112); rows,cols=(4,3) if not s else (3,2); rh,cw=H/rows,W/cols; sw=5 if not s else 11
    o=f'<rect x="{X}" y="{Y}" width="{W}" height="{H}" rx="9" fill="#fff"/><path d="M{X} {Y+rh}V{Y+9}a9 9 0 0 1 9 -9H{X+W-9}a9 9 0 0 1 9 9V{Y+rh}Z" fill="{T_}"/>'
    g=''.join(f'M{X} {Y+rh*i}H{X+W}' for i in range(1,rows))+''.join(f'M{X+cw*i} {Y}V{Y+H}' for i in range(1,cols))
    return o+f'<path d="{g}" stroke="{T_}" stroke-width="{sw}" fill="none"/><rect x="{X}" y="{Y}" width="{W}" height="{H}" rx="9" fill="none" stroke="{T_}" stroke-width="{sw}"/>'
def m_tsv(s):
    X,Y,W,H=(72,82,112,108) if not s else (64,80,128,118); o=''
    for i in range(3):
        y=Y+14+i*(H-28)/2; c=T_ if i==0 else G; a=11 if not s else 17; w=30 if not s else 34; h=11 if not s else 20; x1=X+w+9; x2=X+W-w-9
        o+=bar(X,y-h/2,w,c,h)+bar(X+W-w,y-h/2,w,c,h)+f'<path d="M{x1} {y}H{x2}M{x2-a*.8:.1f} {y-a*.8:.1f}L{x2} {y}L{x2-a*.8:.1f} {y+a*.8:.1f}" stroke="{T_}" stroke-width="{6 if not s else 10}" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
    return o
def m_json(s):
    # upright braces round two values: straight stems, a short curl at the ends and a small point in the middle
    if s: d,w='M106 80H102Q88 80 88 94V118Q88 134 74 134Q88 134 88 150V174Q88 188 102 188H106',17
    else: d,w='M98 82H94Q82 82 82 94V122Q82 136 70 136Q82 136 82 150V178Q82 190 94 190H98',9
    o=''.join(f'<path d="{d}"{t} fill="none" stroke="{T_}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>' for t in('',' transform="matrix(-1 0 0 1 256 0)"'))
    return o+(f'<circle cx="128" cy="134" r="13" fill="{T_}"/>' if s else bar(106,110,44,T_,10)+bar(106,132,44,G,8)+bar(106,154,28,G,8))
def m_yaml(s):
    if s: return ''.join(f'<circle cx="{x}" cy="{y}" r="13" fill="{R}"/>'+bar(x+24,y-10,w,c,20) for x,y,w,c in((78,92,84,R),(104,136,58,G),(104,180,58,G)))
    return f'<path d="M80 96V174M80 126H100M80 150H100M80 174H100" stroke="{R}" stroke-opacity=".45" stroke-width="5" fill="none" stroke-linecap="round"/><circle cx="80" cy="94" r="9" fill="{R}"/>'+bar(97,88,72,R,12)+''.join(f'<circle cx="104" cy="{y}" r="7" fill="{R}"/>'+bar(118,y-4,w,G,8) for y,w in((126,58),(150,40),(174,52)))
def m_csl(s): return glyph('”',128,238,220,R,True) if s else glyph('“',68,158,110,R)+bar(134,96,42,G,8)+bar(134,116,30,G,8)+lines(156,[100,100,62])
def m_lua(s): return f'<g transform="translate(128 136) scale({1.35 if s else 1})"><path d="M-46 -42H46a6 6 0 0 1 4.5 10L14 8V38a6 6 0 0 1 -2.600 5L-5 53a6 6 0 0 1 -9 -5V8L-50.500 -32a6 6 0 0 1 4.500 -10Z" fill="{R}"/></g>'
def m_hst(s):
    if s: return f'<path d="M84 100V170" stroke="{N}" stroke-opacity=".45" stroke-width="12"/><circle cx="84" cy="100" r="19" fill="{N}"/>'+bar(118,89,68,N,22)+f'<circle cx="84" cy="168" r="15" fill="#fff" stroke="{N}" stroke-width="10"/>'+bar(118,157,52,G,22)
    o=f'<path d="M82 96V180" stroke="{N}" stroke-width="6" stroke-opacity=".45" stroke-linecap="round"/>'
    for i,y in enumerate((96,134,172)): o+=f'<circle cx="82" cy="{y}" r="11" fill="{N if i==0 else "#fff"}" stroke="{N}" stroke-width="5"/>'+bar(106,y-5,(70,58,64)[i],N if i==0 else G,10)
    return o
def pdf(s):
    o=page(['RED']); x,w,h=(66,28,106) if not s else (66,38,146)
    o+=bar(108,86,56,INK,11)+bar(108,105,34,G,7)+''.join(bar(a,148+i*16,50 if i<4 else 34,G,7) for a in(72,134) for i in range(5)) if not s else ''.join(bar(122,y,68,G,18) for y in(104,142))+bar(68,192,122,G,18)
    return o+f'<g filter="url(#s)"><path d="M{x} 14H{x+w}V{14+h}L{x+w/2} {14+h-w*.55:.1f}L{x} {14+h}Z" fill="url(#RED)"/></g>'
def kit(s,mark=''):
    o=''
    for c,a,x in (('TEAL',-20,-14),('ROSE',-4,0),('NAVY',12,14)): o+=f'<g transform="translate({128+x} 132) rotate({a})" filter="url(#s)"><rect x="-62" y="-88" width="124" height="176" rx="14" fill="url(#{c})"/><rect x="-61" y="-87" width="122" height="174" rx="13" fill="none" stroke="#fff" stroke-opacity=".5" stroke-width="{2 if not s else 5}"/></g>'
    return o+(f'<g transform="translate(142 132) rotate(12) scale({1 if not s else 1.25})">{mark}</g>' if mark else '')
def tpl(s):
    if s: return f'<rect x="-40" y="-56" width="80" height="34" rx="6" fill="{CREAM}"/><rect x="-40" y="-8" width="34" height="58" rx="6" fill="{CREAM}" fill-opacity=".6"/><rect x="8" y="-8" width="32" height="58" rx="6" fill="{CREAM}"/>'
    return f'<rect x="-42" y="-56" width="84" height="26" rx="6" fill="{CREAM}"/><rect x="-42" y="-20" width="38" height="70" rx="6" fill="{CREAM}" fill-opacity=".55"/><rect x="6" y="-20" width="36" height="30" rx="6" fill="{CREAM}"/><rect x="6" y="20" width="36" height="30" rx="6" fill="{CREAM}" fill-opacity=".55"/>'
B=lambda k,m:(lambda s:page(k)+m(s))
ICONS=dict(md=B(['NAVY'],m_md),tex=B(['NAVY'],m_tex),typ=B(['NAVY'],m_typ),bib=B(['TEAL'],m_bib),csv=B(['TEAL'],m_csv),tsv=B(['TEAL'],m_tsv),json=B(['TEAL'],m_json),yaml=B(['ROSE'],m_yaml),csl=B(['ROSE'],m_csl),lua=B(['ROSE'],m_lua),pdf=pdf,mdz=B(['TEAL','ROSE'],m_md),hst=B(['TEAL','ROSE'],m_hst),kit=kit)
def line(d,s,w=11,w2=13): return f'<path d="{d}" fill="none" stroke="{CREAM}" stroke-width="{w2 if s else w}" stroke-linecap="round" stroke-linejoin="round"/>'
def eng(s): return line('M-38 0H18M-6 -26L20 0L-6 26M40 -34V34',s)                 # text goes in, a page comes out
def code(s): return line('M-34 -27L-7 0L-34 27M6 29H36',s)
def app(s): return line('M-32 -36H32Q42 -36 42 -26V26Q42 36 32 36H-32Q-42 36 -42 26V-26Q-42 -36 -32 -36Z',s,10)+f'<path d="M-42 -14V-26Q-42 -36 -32 -36H32Q42 -36 42 -26V-14Z" fill="{CREAM}"/>'+('' if s else line('M-22 8H22',s,9))
def theme(s): return ''.join(f'<circle cx="{x}" cy="{y}" r="{19 if not s else 22}" fill="{c}" stroke="{CREAM}" stroke-width="{4 if not s else 0}"/>' for x,y,c in((-23,-16,'#F4C15C'),(23,-16,'#67C2C0'),(0,24,'#E7879C')))
for n_,m_ in(('template',tpl),('engine',eng),('code',code),('theme',theme),('app',app)): ICONS['kitz-'+n_]=(lambda m:lambda s:kit(s,m(s)))(m_)
def m_qmd(s):                                   # text above, and below it the code that runs
    o='<path d="M46 %s H210V221a13 13 0 0 1 -13 13H59a13 13 0 0 1 -13 -13Z" fill="url(#NAVY)"/>'%(148 if not s else 142)
    if s: return o+glyph('#',122,130,92,N,True)+'<path d="M76 168L98 188L76 208" fill="none" stroke="#fff" stroke-width="15" stroke-linecap="round" stroke-linejoin="round"/>'+bar(122,180,58,'#fff',17)
    return glyph('#',74,122,58,N)+bar(122,97,52,N,11)+o+'<path d="M74 168L87 180L74 192" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>'+bar(98,176,84,'#fff',8)+bar(98,196,52,'#fff" fill-opacity=".6',8)
ICONS['qmd']=B(['NAVY'],m_qmd)
# LaTeX's own files and the style sheet, on the sheet of styles
ROSY='#D58A9B'
def m_sty(s):   # a package adds commands
    if s: return glyph('\\',98,186,130,R,True)+f'<path d="M160 108V168M130 138H190" stroke="{R}" stroke-width="20" stroke-linecap="round"/>'
    return glyph('\\',74,130,68,R)+f'<path d="M146 88V124M128 106H164" stroke="{R}" stroke-width="11" stroke-linecap="round"/>'+lines(156,[100,100,62])
def m_cls(s):                                   # the plan of a whole page
    b=lambda x,y,w,h,c,r=5:f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{c}"/>'
    if s: return b(68,88,120,30,R,7)+b(68,130,52,74,ROSY,7)+b(134,130,54,74,ROSY,7)
    return glyph('\\',78,124,56,R)+bar(118,100,58,R,11)+b(78,142,100,22,R)+b(78,172,44,34,ROSY)+b(132,172,46,34,ROSY)
def m_css(s):   # a brush
    return f'<g transform="translate(128 146) rotate(45) scale({1.12 if s else .92})"><rect x="-9" y="-66" width="18" height="60" rx="8" fill="{ROSY}"/><rect x="-15" y="-10" width="30" height="16" rx="4" fill="{G}"/><path d="M-15 10H15C20 34 10 48 -2 64C-6 50 -22 34 -15 10Z" fill="{R}"/></g>'
# what goes in and what comes out besides: plain text, a drawing, a web page
SKY,TEALY,RD='#8FAEE0','#9ED0CF','#C93A2F'
def m_txt(s): return ''.join(bar(66,y,w,N if y<100 else SKY,20) for y,w in((84,124),(124,124),(164,74))) if s else ''.join(bar(74,y,w,N if y<100 else G,9) for y,w in((88,108),(110,108),(132,108),(154,108),(176,64)))
def m_svg(s):  # a curve and its handles
    w,r=(9,10) if not s else (17,17)
    y0,y1,x0,x1=(178,94,78,178) if not s else (182,98,76,180)
    q=lambda x,y,z:f'<rect x="{x-z}" y="{y-z}" width="{2*z}" height="{2*z}" rx="{z*.3:.1f}" fill="#fff" stroke="{T_}" stroke-width="{w*.75:.1f}"/>'
    o='' if s else f'<path d="M{x0} {y0}V{y1+6}M{x1} {y1}V{y0-6}" stroke="{TEALY}" stroke-width="6" stroke-linecap="round"/><circle cx="{x0}" cy="{y1}" r="8" fill="{T_}"/><circle cx="{x1}" cy="{y0}" r="8" fill="{T_}"/>'
    return o+f'<path d="M{x0} {y0}C{x0} {y1} {x1} {y0} {x1} {y1}" fill="none" stroke="{T_}" stroke-width="{w}" stroke-linecap="round"/>'+q(x0,y0,r)+q(x1,y1,r)
def tag(x,y,k,w): return f'<path d="M{x-18*k:.1f} {y-24*k:.1f}L{x-42*k:.1f} {y}L{x-18*k:.1f} {y+24*k:.1f}M{x+18*k:.1f} {y-24*k:.1f}L{x+42*k:.1f} {y}L{x+18*k:.1f} {y+24*k:.1f}M{x+7*k:.1f} {y-30*k:.1f}L{x-7*k:.1f} {y+30*k:.1f}" fill="none" stroke="{RD}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'
def m_html(s):                                  # a tag
    return tag(128,142,1.45,17) if s else tag(128,112,1,9)+lines(168,[100,62])
for n_,b_,m_ in(('sty','ROSE',m_sty),('cls','ROSE',m_cls),('css','ROSE',m_css),('txt','NAVY',m_txt),('svg','TEAL',m_svg),('html','RED',m_html)): ICONS[n_]=B([b_],m_)
def m_tmpl(s):                                  # a template of Pandoc's: the plan that a template kit has too
    b=lambda x,y,w,h,c,q=6:f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{q}" fill="{c}"/>'
    if s: return b(66,86,124,34,R,8)+b(66,132,56,72,ROSY,8)+b(134,132,56,30,R,8)+b(134,174,56,30,ROSY,8)
    return b(76,88,104,28,R)+b(76,126,48,70,ROSY)+b(134,126,46,30,R)+b(134,166,46,30,ROSY)
ICONS['template']=B(['ROSE'],m_tmpl)
# Backups: `bak` for any .bak, and `bak-NAME` made from every icon above: grey sheets, the page and its mark faded, the way back as a sign.
# Below 64 pixels the sign would only smear, so there the grey sheet alone says "an old copy".
GRAD.update(KRAFT=('#C9C3B6','#9D968A'),OLD=('#FBF9F3','#E6DFCF'))
SIGN='#7A7366'
def back(s,x,y,k,c,w=11):                      # an arrow that goes round to the left, back to where it began
    r=34; p=lambda d:f'{r*math.cos(math.radians(d)):.1f} {r*math.sin(math.radians(d)):.1f}'; a,b=p(-150).split(); h=15 if not s else 18
    return f'<g transform="translate({x} {y}) scale({k})" fill="none" stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"><path d="M{p(-150)}A{r} {r} 0 1 1 {p(150)}"/><path d="M{float(a)-2:.1f} {float(b)-h-4:.1f}V{b}H{float(a)+h+2:.1f}"/></g>'
ICONS['bak']=lambda s:page(['KRAFT'])+back(s,128,138,1 if not s else 1.24,SIGN,11 if not s else 15.3)
def fade(colour,share):                         # towards the paper
    a,b=(tuple(int(h[i:i+2],16) for i in(1,3,5)) for h in(colour,'#EFEADD')); return '#'+''.join(f'{round(x+(y-x)*share):02X}' for x,y in zip(a,b))
def old(name):
    def f(s):
        o=ICONS[name](s)
        for g in('NAVY','TEAL','ROSE'): o=o.replace(f'url(#{g})','url(#KRAFT)')
        if name in('pdf','html'): o=o.replace('url(#RED)','url(#KRAFT)',1)      # the sheet; the ribbon keeps its colour, faded below
        o=o.replace('url(#PAPER)','url(#OLD)').replace('fill="url(#RED)"',f'fill="{fade("#C93A2F",.3)}"')
        for c in(N,T_,R,G,INK,ROSY,SKY,TEALY,RD): o=o.replace(c,fade(c,.3 if not s else .15))
        return o if s else o+f'<circle cx="190" cy="204" r="36" fill="{SIGN}" stroke="#FBF9F3" stroke-width="7"/>'+back(s,190,204,.52,'#FFFFFF',12)
    return f
for n_ in [n for n in ICONS if n!='bak']: ICONS['bak-'+n_]=old(n_)
def svg(name,small):
    body=ICONS[name](small); used=[g for g in GRAD if f'url(#{g})' in body]
    if name.removeprefix('bak-') in('mdz','hst'): body=f'<g transform="translate(10 6) scale(.955)">{body}</g>'
    d=''.join(f'<linearGradient id="{g}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{GRAD[g][0]}"/><stop offset="1" stop-color="{GRAD[g][1]}"/></linearGradient>' for g in used)
    d+='<filter id="s" x="-20%" y="-20%" width="140%" height="150%"><feGaussianBlur in="SourceAlpha" stdDeviation="4"/><feOffset dy="3"/><feComponentTransfer><feFuncA type="linear" slope=".35"/></feComponentTransfer><feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256"><title>.{name.split("-")[1]+".bak" if name.startswith("bak-") else name.split("-")[0]}</title><defs>{d}</defs>{body}</svg>\n'
if __name__=='__main__':
    out=sys.argv[1]; os.makedirs(out,exist_ok=True)
    for n in ICONS:
        for s in(False,True): open(f'{out}/{n}{"-small" if s else ""}.svg','w',encoding='utf-8').write(svg(n,s))
    print(len(ICONS),'icons')
