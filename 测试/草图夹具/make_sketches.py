"""Draw 20 synthetic queries from scratch. Run with Python 3.10+ and Pillow 10.1+.

No assets, PDFs, reference images, local fonts, or network access are needed.
The labels are evaluation annotations only. All plotted coordinates are fictitious.
"""
from pathlib import Path
from math import cos, sin, pi, atan2, exp, hypot
from random import Random
import json

from PIL import Image, ImageDraw, ImageFont


BASE = Path(__file__).resolve().parent
SEED = 20261226
SS = 3
INK, BLUE, RUST, GOLD = "#36424d", "#397285", "#bf5e45", "#b58d39"
PALE, COOL, WARM, FAINT = "#e4ebef", "#c3dfe2", "#f0d0bb", "#9eabb0"
PAPER = "#fffefa"

# q and acceptable exemplars were assigned from text descriptions alone.
PROBES = [
    ("框架", "想把两个模块并联、串联和换序的三种接法排在一起，输入输出怎么对齐？",
     [("P6036e8d045e9b9f3", 2)], "同一对模块的三种接法逐行排列，固定两端，能直接看出并联与串行次序的差别。"),
    ("框架", "时序模型一路看变量关系，一路看时间，原始读数还要绕过这两路送到评分端。",
     [("P9d6a09f46bcead50", 1)], "多条输入序列分到关系和时间两支，实测值另有直达评分的路径。"),
    ("框架", "四方交换消息，想把同一阶段的几次往返用括号归到一块儿。",
     [("Pb1f9d0325e12dac6", 3)], "四列生命线接收跨列消息，侧边括号划出阶段，保留了时间先后。"),
    ("框架", "文档先共用一套向量表示，接着分上下两支，最后汇成一个结果，怎么摆清楚？",
     [("Pc978ec25f35ddc4d", 1)], "共享的文档和向量表示在前，随后分支并在同一输出处汇合。"),
    ("框架", "视频编码里好几个候选得先选一个再参与运算，反馈箭头想沿图边走。",
     [("R16", 1)], "候选先送至选择节点，再经过独立运算符，回路沿外缘返回。"),
    ("折线", "阈值扫一遍只有一条先升后降的曲线，怎么让选中的点更显眼？",
     [("R07", 3)], "单曲线保留扫描邻点，单独突出所选阈值。"),
    ("折线", "比较特征数量对四项指标的影响，四幅小图想共用方法配色和点形。",
     [("Pce881e6b1980a3ce", 6), ("Pce881e6b1980a3ce", 7)], "两图都把相应四项指标分面比较，前者完整展示四格，后者分布在相邻两页，均可参考指标与分面对应。"),
    ("折线", "不同学习率的损失曲线到后面挤在一起了，想在主图空白处放大尾段。",
     [("R31", 4)], "主图保留初期变化，内嵌的放大图呈现训练末段。"),
    ("折线", "训练和验证各有损失、准确率两条线，想让四条线共用一个轮次轴。",
     [("Pf739dff33dd2489f", 5)], "同一面板上训练与验证各对应两项指标，共用按轮次组织的横轴。"),
    ("分组柱", "两套数据左右分开，每个指标都对比筛选前后的特征集，柱子怎么配对？",
     [("Pce881e6b1980a3ce", 8)], "面板按数据集分开，每个指标下用分组柱对照所选子集与全集。"),
    ("分组柱", "三个测试子集上比较几种方法的 AUC，灰度印刷想用不同纹理，柱顶还得标数。",
     [("P1a6a9fb982cb3e86", 4)], "灰度成组柱按子集组织，纹理区分方法，柱顶直接标值。"),
    ("分组柱", "消融实验有三种配置，想让每组指标下的柱子顺序和图例完全一致。",
     [("R01", 6)], "每组用同一指标比较三个配置，柱序和图例次序一致。"),
    ("分组柱", "挑两位用户左右对照，每个人都要看训练集和测试集的百分比构成。",
     [("R12", 1)], "两个对象各自成面板，每个面板成对放置百分比堆叠柱。"),
    ("散点/统计", "速度和准确率要放在一张图里，一个方法标一个点，名字就写在旁边。",
     [("R07", 4)], "方法是二维散点的观察单位，横纵轴展示速度与精度的取舍，并直接标注名称。"),
    ("散点/统计", "三套数据上看两版模型的特征点云，怎么排才能上下对着看类别重叠？",
     [("Pf43060ff63f54783", 3)], "上下两行区分模型，三列对应数据集，适合逐列比较点云重叠程度。"),
    ("散点/统计", "每组都想保留箱线图，再把额外标出来的中心值连成趋势线。",
     [("P05f694df06bb579e", 9), ("P05f694df06bb579e", 12)], "两者均在各组箱体上叠加单独的圆点连线。后者明确为均值，前者仅借鉴独立点线与箱体的排法。"),
    ("散点/统计", "两种打分规则各一张分类混淆热图，想并排看对角线和容易分错的格子。",
     [("R07", 5)], "两种评分各一张类别矩阵，横纵类别对应，适于比较对角线与非对角线。"),
    ("图像/信号", "三种条件下都要对照输入语谱和两种处理结果，九张图能不能只用一根色条？",
     [("R23", 8)], "三行条件和三列输入及结果构成九格，右侧共用色条。"),
    ("图像/信号", "想把遮挡前后的两张时频图竖着排进单栏，好找出消失的横带和竖带。",
     [("Pf6656308bc1dd843", 6)], "纵向配对的频谱在时间、频率和色标位置上对应，体现横纵遮挡。"),
    ("图像/信号", "语音处理前后都要画识别路径，下面想配局部语谱和两次识别结果。",
     [("R23", 1)], "左右各一条识别路径，处理环节在中央，局部语谱和结果在下方对应。"),
]


class Pen:
    """A simple deterministic ink stroke with a slight bend between endpoints."""

    def __init__(self, n, w, h):
        self.img = Image.new("RGB", (SS * w, SS * h), PAPER)
        self.d = ImageDraw.Draw(self.img)
        self.w, self.h = w, h
        self.r = Random(SEED + n)
        self.fonts = {}

    def line(self, points, color=INK, width=2, dashed=False):
        for (x, y), (xx, yy) in zip(points, points[1:]):
            dist = hypot(xx-x, yy-y)
            steps = max(1, round(dist / (6 if dashed else 14)))
            last = round(x*SS), round(y*SS)
            for j in range(1, steps+1):
                v = j / steps
                noise = 0.95 if j < steps else 0
                p = (round((x + v*(xx-x) + self.r.uniform(-noise,noise))*SS),
                     round((y + v*(yy-y) + self.r.uniform(-noise,noise))*SS))
                if not dashed or j % 2 == 1:
                    self.d.line((last, p), fill=color, width=round(width*SS))
                last = p

    def arrow(self, points, color=INK, dashed=False):
        self.line(points, color, 2.1, dashed)
        x,y = points[-1]
        u,v = points[-2]
        a = atan2(v-y, u-x)
        for b in (a-.43, a+.43):
            self.line([(x+10*cos(b), y+10*sin(b)), (x,y)], color, 2.2)

    def rect(self,x,y,w,h,fill=None,stroke=INK,width=1.8):
        if fill:
            self.d.rectangle((x*SS,y*SS,(x+w)*SS,(y+h)*SS),fill=fill)
        if stroke:
            self.line([(x,y),(x+w,y),(x+w,y+h),(x,y+h),(x,y)],stroke,width)

    def dot(self,x,y,r=4,fill=INK,stroke=None):
        self.d.ellipse(((x-r)*SS,(y-r)*SS,(x+r)*SS,(y+r)*SS),
                       fill=fill,outline=stroke,width=round(1.5*SS))

    def word(self,x,y,t,size=16,c=INK):
        if size not in self.fonts:
            self.fonts[size] = ImageFont.load_default(size=size*SS)
        self.d.text((x*SS,y*SS),t,fill=c,font=self.fonts[size],anchor="mm")

    def block(self,x,y,w,h,label,fill=PALE):
        self.rect(x,y,w,h,fill)
        self.word(x+w/2,y+h/2,label)

    def axes(self,x,y,w,h,n=5):
        self.line([(x,y),(x,y+h),(x+w,y+h)],INK,2.1)
        for j in range(1,n+1):
            xx = x + w*j/(n+1)
            self.line([(xx,y+h),(xx,y+h+5)],INK,1.6)
        for j in range(1,5):
            yy = y + h*j/5
            self.line([(x-5,yy),(x,yy)],INK,1.6)

    def plot(self,x,y,w,h,ys,color=BLUE,marker=0,dashed=False):
        points = [(x+i*w/(len(ys)-1),y+h*(1-v)) for i,v in enumerate(ys)]
        self.line(points,color,2.2,dashed)
        for xx,yy in points:
            if marker==1:
                self.dot(xx,yy,3.6,PAPER,color)
            if marker==2:
                self.rect(xx-3,yy-3,6,6,PAPER,color,1.5)

    def grid(self,x,y,w,h,n,m):
        self.rect(x,y,w,h,COOL)
        for i in range(1,n):
            self.line([(x+w*i/n,y),(x+w*i/n,y+h)],BLUE,1.2)
        for i in range(1,m):
            self.line([(x,y+h*i/m),(x+w,y+h*i/m)],BLUE,1.2)

    def wave(self,x,y,w,amplitude=15,freq=5):
        pts=[]
        for i in range(70):
            z=i/69
            t=sin(z*freq*2*pi)*(.55-.35*cos(z*5*pi))+.22*sin(z*47)
            pts.append((x+w*z, y+amplitude*t))
        self.line(pts,BLUE,1.9)

    def save(self,name):
        self.img.resize((self.w,self.h),Image.Resampling.LANCZOS).save(
            BASE / name, format="PNG", compress_level=8)


def architecture(n):
    if n == 1:
        p=Pen(n,520,390)
        for j,y in enumerate((72,202,320)):
            p.block(24,y-18,60,36,"in")
            p.block(435,y-18,60,36,"out")
            if j==0:
                for name,yy,col in (("A",y-29,COOL),("B",y+29,WARM)):
                    p.arrow([(84,y),(130,y),(130,yy),(207,yy)])
                    p.block(207,yy-18,103,36,name,col)
                    p.arrow([(310,yy),(377,yy),(377,y),(435,y)])
            else:
                a,b= (("A",COOL),("B",WARM)) if j==1 else (("B",WARM),("A",COOL))
                p.block(152,y-20,76,40,*a)
                p.block(290,y-20,76,40,*b)
                for x0,x1 in ((84,152),(228,290),(366,435)):
                    p.arrow([(x0,y),(x1,y)])
            if j<2:
                p.line([(25,y+69),(495,y+69)],FAINT,1.1,True)
    elif n==2:
        p=Pen(n,720,320)
        for j in range(3):
            p.wave(28,105+j*40,120,14,3+j)
        for y in [80,217]:
            p.arrow([(153,144),(194,144),(194,y),(256,y)])
        nodes=[(275,79),(309,40),(359,66),(340,118),(389,104)]
        for i,j in ((0,1),(0,3),(1,2),(1,3),(2,3),(2,4),(3,4)):
            p.line([nodes[i],nodes[j]])
        for pt in nodes:
            p.dot(*pt,8,COOL,INK)
        p.grid(267,183,125,68,6,3)
        for y in [80,217]:
            p.arrow([(403,y),(475,y),(475,144),(551,144)])
        p.block(551,115,121,58,"score",WARM)
        p.arrow([(88,207),(88,285),(610,285),(610,174)],RUST,True)
    elif n==3:
        p=Pen(n,655,390)
        xx=[130,282,438,579]
        for i,x in enumerate(xx):
            p.block(x-39,25,78,36,chr(65+i),COOL)
            p.line([(x,61),(x,363)],FAINT,1.7,True)
        for i,(a,b) in enumerate(((0,2),(2,1),(1,3),(3,1),(1,2),(2,0))):
            y=101+i*45
            p.arrow([(xx[a],y),(xx[b],y)],BLUE if i<3 else INK)
        for i,y in enumerate((78,214)):
            p.line([(80,y),(60,y),(60,y+123),(80,y+123)],RUST,2.4)
            p.word(35,y+60,str(i+1),18,RUST)
    elif n==4:
        p=Pen(n,730,286)
        for i in [2,1,0]:
            x,y=34+i*8,102-i*8
            p.rect(x,y,62,86,PAPER)
            for j in range(4):
                p.line([(x+11,y+15+14*j),(x+47,y+15+14*j)],FAINT,1.6)
        p.arrow([(121,142),(180,142)])
        p.grid(183,90,57,104,3,7)
        for y,col,name in ((64,COOL,"A"),(221,WARM,"B")):
            p.arrow([(241,142),(303,142),(303,y),(360,y)])
            p.block(360,y-28,125,56,name,col)
            p.arrow([(485,y),(550,y),(550,142),(612,142)])
        p.block(612,119,89,46,"out")
    else:
        p=Pen(n,715,335)
        for j,y in enumerate((51,138,225)):
            p.block(32,y-20,113,40,"opt "+str(j+1),COOL)
            p.arrow([(145,y),(185,y),(242,138+(j-1)*30)])
        p.block(242,90,101,96,"select",WARM)
        p.arrow([(343,138),(412,138)])
        p.dot(435,138,21,PAPER,INK)
        p.word(435,137,"+",26)
        p.arrow([(435,44),(435,117)])
        p.arrow([(457,138),(524,138)])
        p.block(524,110,110,56,"encode")
        p.arrow([(634,138),(694,138)])
        p.arrow([(656,138),(656,297),(89,297),(89,246)],RUST)
    return p


def curves(n):
    if n==6:
        p=Pen(n,488,310)
        p.axes(50,31,400,232,9)
        ys=[.12,.24,.48,.73,.84,.79,.63,.45,.30,.18]
        p.plot(65,31,367,232,ys,BLUE,1)
        x,y=65+367*4/9,31+232*(1-ys[4])
        p.dot(x,y,6,RUST)
        p.line([(x,y+8),(x,263)],RUST,1.5,True)
        p.word(x,283,"t*",16,RUST)
    elif n==7:
        p=Pen(n,750,433)
        for j in range(4):
            x,y=47+j%2*365,42+j//2*209
            p.axes(x,y,298,147)
            p.word(x+150,y-18,"("+chr(97+j)+")")
            for i in (0,1):
                vals=[.21+.47*(1-exp(-k/2.5))+.09*sin(k*.71+j)+i*.12+p.r.uniform(-.08,.08)
                      for k in range(9)]
                p.plot(x+11,y,272,147,vals,[BLUE,RUST][i],i+1,i==1)
    elif n==8:
        p=Pen(n,687,344)
        p.axes(42,23,611,276,9)
        tails=[]
        for i in range(3):
            vals=[.84*exp(-k/(2.8+i*.25))+.05+i*.024+.01*cos(i+k*1.1) for k in range(30)]
            p.plot(54,23,581,276,vals,(INK,FAINT,BLUE)[i])
            # The inset rescales exactly the sampled values inside the marked region.
            tails.append([v/.14 for v in vals[-9:]])
        p.rect(459,258,186,37,None,RUST,1.7)
        p.line([(459,258),(350,190)],RUST,1.4,True)
        p.line([(645,258),(621,190)],RUST,1.4,True)
        p.rect(350,38,271,152,PAPER,INK)
        p.axes(370,52,234,117)
        for i,vals in enumerate(tails):
            p.plot(380,52,214,117,vals,(INK,FAINT,BLUE)[i],1+i%2)
    else:
        p=Pen(n,520,336)
        p.axes(42,56,448,242,7)
        for i in range(4):
            x=55+i*111
            col=BLUE if i<2 else RUST
            p.line([(x,26),(x+28,26)],col,2.3,i%2==1)
            p.word(x+63,26,("L tr","L val","A tr","A val")[i],14)
            pts=[]
            for k in range(26):
                scale=exp(-k/(4.5+i*.5))
                val=(.8*scale+.09 if i<2 else .90-.67*scale)
                val+=.06*(i%2)*(1 if i<2 else -1)+p.r.uniform(-.019,.019)
                pts.append(val)
            p.plot(55,56,424,242,pts,col,0,i%2==1)
        p.word(269,318,"epoch",15)
    return p


def bars(n):
    if n==10:
        p=Pen(n,735,279)
        for j in range(2):
            x=34+j*363
            p.word(x+155,24,"Set "+chr(65+j))
            p.axes(x,51,308,195,4)
            for k in range(4):
                base=246
                for i in range(2):
                    h=(122,158,77,136)[k]+p.r.randint(-18,12)+i*10
                    p.rect(x+62*(k+1)-21+22*i,base-h,19,h,(COOL,WARM)[i])
    elif n==11:
        p=Pen(n,508,330)
        p.axes(39,32,440,255,3)
        for j in range(3):
            for i in range(3):
                value=(62,78,87,54,65,78,76,61,71)[j*3+i]
                x=39+110*(j+1)-42+i*29
                h=round(value*2.5)
                p.rect(x,287-h,25,h,PAPER,INK)
                p.word(x+12,274-h,str(value),13)
                for y in range(294-h,284,8 if i==0 else 6):
                    if i==0:
                        p.line([(x+2,y),(x+23,y)],INK,1)
                    elif i==1:
                        p.line([(x+2,y+2),(x+23,y-4)],INK,1)
                    else:
                        p.line([(x+2,y-4),(x+23,y+2)],INK,1)
            p.word(39+110*(j+1),309,"S"+str(j+1),14)
    elif n==12:
        p=Pen(n,495,318)
        cols=(COOL,WARM,"#e9db9f")
        p.axes(41,52,421,226,4)
        for i,col in enumerate(cols):
            p.rect(153+88*i,18,17,14,col)
            p.word(183+88*i,25,chr(65+i),15)
        for j in range(4):
            for i in range(3):
                height=(125,173,98,146)[j]+(2,26,10)[i]+p.r.randint(-11,11)
                p.rect(41+84*(j+1)-31+21*i,278-height,18,height,cols[i])
            p.word(41+84*(j+1),297,"M"+str(j+1),14)
    else:
        p=Pen(n,551,318)
        for j in range(2):
            x=53+j*270
            p.axes(x,47,191,218,2)
            p.word(x+95,22,"U"+str(j+1))
            p.word(x-22,47,"100",14)
            p.word(x-16,264,"0",14)
            for i in range(2):
                a,b=((76,44),(100,50),(35,84),(80,86))[j*2+i]
                y=47
                for h,col in zip((a,b,218-a-b),(COOL,WARM,PALE)):
                    p.rect(x+64*(i+1)-21,y,42,h,col)
                    y+=h
                p.word(x+64*(i+1),288,("tr","test")[i],14)
    return p


def statistics(n):
    if n==14:
        p=Pen(n,624,346)
        p.axes(58,34,531,262)
        p.word(39,21,"acc.",16)
        p.word(324,321,"fps",17)
        for j,(x,y) in enumerate([(102,240),(154,162),(219,178),(189,93),
                                  (321,136),(376,61),(421,191),(547,117)]):
            p.dot(x,y,6,BLUE if j!=5 else RUST)
            p.word(x+17,y-10,chr(65+j),16)
    elif n==15:
        p=Pen(n,738,397)
        for j in range(6):
            x=54+j%3*226
            y=44+j//3*175
            p.rect(x,y,200,141,PAPER)
            if j<3:
                p.word(x+100,23,"D"+str(j+1))
            if j%3==0:
                p.word(27,y+70,"A" if j==0 else "B")
            for i in range(2):
                side=1 if i else -1
                for k in range(52):
                    dx=p.r.gauss(0,23) + side*((16,27,12,48,50,43)[j])
                    dy=p.r.gauss(0,16)+side*(20 if j>=3 else 6)+dx*.12
                    xx=min(191,max(9,100+dx))
                    yy=min(133,max(8,70+dy))
                    p.dot(x+xx,y+yy,p.r.uniform(1.8,3.3),(BLUE,RUST)[i])
    elif n==16:
        p=Pen(n,495,313)
        p.axes(41,29,418,242,5)
        middle=[]
        for j,y in enumerate((183,108,141,86,121)):
            x=41+70*(j+1)
            h=(31,40,26,20,29)[j]
            top,bot=y-h-23,y+h+27
            p.line([(x,top),(x,bot)],INK)
            for z in (top,bot):
                p.line([(x-10,z),(x+10,z)])
            p.rect(x-17,y-h,34,2*h,PALE)
            p.line([(x-17,y+3),(x+17,y+3)],INK,2.2)
            middle.append((x,y+p.r.randint(-13,-3)))
        p.line(middle,RUST,2.2)
        for x,y in middle:
            p.dot(x,y,4.3,PAPER,RUST)
    else:
        p=Pen(n,680,325)
        for j in range(2):
            x,y=48+j*337,45
            p.word(x+120,22,"A" if not j else "B")
            for i in range(7):
                for k in range(7):
                    if i==k:
                        col=BLUE
                    elif (i,k) in ([(1,2),(2,1),(5,3),(3,4)] if j==0 else [(5,3),(4,3)]):
                        col="#83b1bf"
                    else:
                        col=p.r.choice((PALE,PAPER,PAPER,"#d3e3e6"))
                    p.rect(x+34*k,y+34*i,34,34,col,None)
            for i in range(8):
                p.line([(x+i*34,y),(x+i*34,y+238)],FAINT,1)
                p.line([(x,y+i*34),(x+238,y+i*34)],FAINT,1)
            p.word(x+119,301,"class",15)
            p.rect(x+34*(2 if j==0 else 3),y+34*(1 if j==0 else 5),34,34,None,RUST,2)
    return p


def spectrum(p,x,y,w,h,variant,condition=0,mask=False):
    # Invented stripe texture. Coordinates and colors do not represent measurements.
    cols=("#f3e3bf","#efd1a5","#d5ccc1","#a7bdba","#6f9eab","#426f88","#30516a")
    nx,ny=42,20
    rng=Random(SEED+101*condition)
    for i in range(nx):
        a=i/nx
        for j in range(ny):
            b=j/ny
            level=.15+.22*rng.random()+.30*b+.13*sin(26*a+condition)
            level+=.20*cos(31*b+3*sin(7*a+condition)+variant*.5)
            level+=.10*abs(sin(61*a))-.07*variant
            k=min(len(cols)-1,max(0,round(level*(len(cols)-1))))
            c=PAPER if mask and (6<=j<=8 or 16<=i<=20) else cols[k]
            x1=x+round(i*w/nx)
            y1=y+round(j*h/ny)
            p.rect(x1,y1,x+round((i+1)*w/nx)-x1,y+round((j+1)*h/ny)-y1,c,None)
    p.rect(x,y,w,h,None,INK,1.6)


def colorbar(p,x,y,h):
    for j,c in enumerate(("#30516a","#426f88","#6f9eab","#a7bdba","#d5ccc1","#efd1a5","#f3e3bf")):
        p.rect(x,y+round(j*h/7),13,round((j+1)*h/7)-round(j*h/7),c,None)
    p.rect(x,y,13,h,None,INK,1.2)


def signals(n):
    if n==18:
        p=Pen(n,774,426)
        for i in range(3):
            p.word(146+225*i,22,("in","A","B")[i],17)
        for j in range(3):
            y=44+j*123
            p.word(22,y+51,str(j+1))
            for i in range(3):
                x=45+225*i
                spectrum(p,x,y,201,103,i,j)
                p.rect(x+46+j*32,y+21,38,44,None,"#a93625",2)
        colorbar(p,729,44,349)
    elif n==19:
        p=Pen(n,423,410)
        for j in range(2):
            y=31+j*198
            spectrum(p,40,y,324,150,0,1,bool(j))
            colorbar(p,378,y,150)
            for k in range(1,6):
                p.line([(40+54*k,y+150),(40+54*k,y+155)],INK,1.3)
            for k in range(1,5):
                p.line([(34,y+30*k),(40,y+30*k)],INK,1.3)
    else:
        p=Pen(n,758,342)
        p.block(316,44,122,52,"process",WARM)
        p.arrow([(246,70),(315,70)])
        p.arrow([(438,70),(512,70)])
        for j,x in enumerate((149,609)):
            p.wave(x-91,70,182,31,4+j)
            p.arrow([(x,108),(x,142)])
            p.block(x-60,142,120,39,"recognize",COOL)
            p.arrow([(x,182),(x,209)])
            spectrum(p,x-101,211,202,68,j,1)
            p.word(x,307,("result A","result B")[j],17)
        p.line([(376,120),(376,316)],FAINT,1.4,True)
    return p


def main():
    tasks=[]
    assert len(PROBES)==20
    for n,(group,q,accept,why) in enumerate(PROBES,1):
        uid=f"V{n:02d}"
        painter=(architecture if n<=5 else curves if n<=9 else bars if n<=13
                 else statistics if n<=17 else signals)
        sketch=painter(n)
        sketch.save(uid+".png")
        tasks.append(dict(id=uid,file=uid+".png",group=group,q=q,accept=accept,why=why))
    (BASE/"tasks.json").write_text(json.dumps(tasks,ensure_ascii=False,indent=2)+"\n",
                                   encoding="utf-8",newline="\n")


if __name__=="__main__":
    main()
