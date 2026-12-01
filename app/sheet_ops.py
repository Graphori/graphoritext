"""Preenchimento determinístico de valores; sem avaliação de fórmulas."""
import re
from datetime import datetime,timedelta
from decimal import Decimal,InvalidOperation


def number(value):
    value=str(value)
    if not re.fullmatch(r'[+-]?\d+(?:[.,]\d+)?',value):return None
    try:return Decimal(value.replace(',','.'))
    except InvalidOperation:return None

def infer_pattern(seeds,mode='auto'):
    """Retorna função que produz o item i após o último valor da seleção."""
    seeds=[str(v) for v in seeds]
    if not seeds:return lambda i:''
    if mode=='copy':return lambda i:seeds[i%len(seeds)]
    # Datas brasileiras e ISO são reconhecidas antes de números/sufixos.
    for fmt in ('%d/%m/%Y','%Y-%m-%d'):
        try:dates=[datetime.strptime(s,fmt) for s in seeds]
        except ValueError:continue
        if len(dates)>1:
            step=dates[1]-dates[0]
            if any(dates[j]-dates[j-1]!=step for j in range(2,len(dates))):break
        elif mode=='series':step=timedelta(days=1)
        else:return lambda i:seeds[0]
        return lambda i:(dates[-1]+step*(i+1)).strftime(fmt)
    nums=[number(v) for v in seeds]
    if all(n is not None for n in nums):
        if len(nums)>1:
            step=nums[1]-nums[0]
            if any(nums[j]-nums[j-1]!=step for j in range(2,len(nums))):return lambda i:seeds[i%len(seeds)]
        elif mode=='series':step=Decimal(1)
        else:return lambda i:seeds[0]
        last=nums[-1];comma=',' in seeds[-1];decimals=max((len(s.split(',' if ',' in s else '.',1)[1]) if '.' in s or ',' in s else 0) for s in seeds)
        padded=all(re.fullmatch(r'0\d+',v) for v in seeds);width=max(map(len,seeds)) if padded else 0
        def numeric(i):
            val=last+step*(i+1)
            out=f'{val:.{decimals}f}' if decimals else str(int(val))
            if width:out=out.zfill(width)
            return out.replace('.',',') if comma else out
        return numeric
    suffix=[re.fullmatch(r'(.*?)(\d+)',s) for s in seeds]
    if all(suffix) and len({m.group(1) for m in suffix})==1:
        values=[int(m.group(2)) for m in suffix];prefix=suffix[0].group(1);width=max(len(m.group(2)) for m in suffix)
        padded=any(len(m.group(2))>1 and m.group(2).startswith('0') for m in suffix)
        if len(values)>1:
            step=values[1]-values[0]
            if any(values[j]-values[j-1]!=step for j in range(2,len(values))):return lambda i:seeds[i%len(seeds)]
        elif mode=='series':step=1
        else:return lambda i:seeds[0]
        def label(i):
            value=str(values[-1]+step*(i+1))
            return prefix+(value.zfill(width) if padded else value)
        return label
    return lambda i:seeds[i%len(seeds)]
