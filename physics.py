"""JPL Table 1 heliocentric fits; ideal Schwarzschild null rays."""
from datetime import datetime, timedelta
from math import cos, sin, sqrt, radians, log1p, pi

J2000 = datetime(2000,1,1,12)
FIRST = (datetime(1800,1,1)-J2000).days+0.5
LAST = (datetime(2050,12,31)-J2000).days+0.5
JPL = "https://ssd.jpl.nasa.gov/planets/approx_pos.html"
EHT = "https://www.eso.org/public/images/eso2208-eht-mwd/"
GR = "https://science.nasa.gov/svs/isolated-black-hole-visualization/"
B_CRITICAL = 1.5 * sqrt(3)
# a, e, I, L, longitude of perihelion, node: value, rate per Julian century.
ELEMENTS = {
'mercury':((.38709927,.20563593,7.00497902,252.25032350,77.45779628,48.33076593),(.00000037,.00001906,-.00594749,149472.67411175,.16047689,-.12534081)),
'venus':((.72333566,.00677672,3.39467605,181.97909950,131.60246718,76.67984255),(.00000390,-.00004107,-.00078890,58517.81538729,.00268329,-.27769418)),
'earth':((1.00000261,.01671123,-.00001531,100.46457166,102.93768193,0),(.00000562,-.00004392,-.01294668,35999.37244981,.32327364,0)),
'mars':((1.52371034,.09339410,1.84969142,-4.55343205,-23.94362959,49.55953891),(.00001847,.00007882,-.00813131,19140.30268499,.44441088,-.29257343)),
'jupiter':((5.20288700,.04838624,1.30439695,34.39644051,14.72847983,100.47390909),(-.00011607,-.00013253,-.00183714,3034.74612775,.21252668,.20469106)),
'saturn':((9.53667594,.05386179,2.48599187,49.95424423,92.59887831,113.66242448),(-.00125060,-.00050991,.00193609,1222.49362201,-.41897216,-.28867794)),
'uranus':((19.18916464,.04725744,.77263783,313.23810451,170.95427630,74.01692503),(-.00196176,-.00004397,-.00242939,428.48202785,.40805281,.04240589)),
'neptune':((30.06992276,.00859048,1.77004347,-55.12002969,44.96476227,131.78422574),(.00026291,.00005105,.00035372,218.45945325,-.32241464,-.00508664)),
}

def elements(name, days):
    if not FIRST <= days <= LAST: raise ValueError("Use dates from 1800 to 2050.")
    base,rate=ELEMENTS[name]
    a,e,i,l,p,n=[a+b*days/36525 for a,b in zip(base,rate)]
    return a,e,radians(i),radians((l-p+180)%360-180),radians(p-n),radians(n)

def anomaly(m,e):
    E=m
    for _ in range(24):
        update=(E-e*sin(E)-m)/(1-e*cos(E))
        E-=update
        if abs(update)<1e-13: break
    return E

def position_with_angle(el, E):
    a,e,i,m,w,n=el
    x=a*(cos(E)-e)
    y=a*sqrt(1-e*e)*sin(E)
    xx=x*cos(w)-y*sin(w)
    yy=x*sin(w)+y*cos(w)
    return (xx*cos(n)-yy*cos(i)*sin(n),xx*sin(n)+yy*cos(i)*cos(n),yy*sin(i))

def orbit(name, days, n=96):
    el=elements(name, days)
    return [position_with_angle(el, i*2*pi/n) for i in range(n+1)]

def planet(name,days):
    el=elements(name,days)
    return position_with_angle(el,anomaly(el[3],el[1]))

def compress(vec, factor=4):
    r=sqrt(sum(x*x for x in vec))
    if r==0: return vec
    return tuple(x*log1p(factor*r)/r for x in vec)

def sky_coords(ra_deg,dec_deg,distance):
    a,d=radians(ra_deg),radians(dec_deg)
    return (distance*cos(d)*cos(a),distance*cos(d)*sin(a),distance*sin(d))

def days_for(value):
    dt=datetime.fromisoformat(value)
    result=(dt-J2000).total_seconds()/86400
    if not FIRST <= result <= LAST: raise ValueError("Use dates from 1800 to 2050.")
    return result

def date_for(days):
    return (J2000+timedelta(days=days)).strftime('%Y-%m-%d')

def clock_ratio(r):
    if r<=1: raise ValueError("A stationary clock requires r > r_s.")
    return sqrt(1-1/r)

def schwarzschild_radius_km(mass):
    if mass<=0: raise ValueError("Mass must be positive.")
    return 2.95325*mass

def ray(b, step=.006, start_r=50):
    """Incoming equatorial null geodesic. b and all coordinates use r_s units."""
    if not 0 < b < start_r or not 0 < step <= .02: raise ValueError("Invalid ray controls.")
    u=1/start_r
    phi=0.
    v=sqrt(1/(b*b)-u*u+u*u*u)
    points=[]
    def f(x): return 1.5*x*x-x
    for j in range(int(25/step)):
        if j%3==0:
            points.append((cos(phi)/u,sin(phi)/u))
        if u>=1:
            points.append((cos(phi),sin(phi)))
            return 'Captured', points
        if v<0 and u<=1/start_r:
            return 'Escapes', points
        k1,l1=v,f(u)
        k2,l2=v+step*l1/2,f(u+step*k1/2)
        k3,l3=v+step*l2/2,f(u+step*k2/2)
        k4,l4=v+step*l3,f(u+step*k3)
        uu=u+step*(k1+2*k2+2*k3+k4)/6
        vv=v+step*(l1+2*l2+2*l3+l4)/6
        if uu>=1:
            theta=phi+step*(1-u)/(uu-u)
            points.append((cos(theta),sin(theta)))
            return 'Captured', points
        if uu<=1/start_r and vv<0: return 'Escapes', points
        u,v,phi=uu,vv,phi+step
    return 'Near critical / integration limit',points
