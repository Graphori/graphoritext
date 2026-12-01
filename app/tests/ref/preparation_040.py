"""Propostas lexicais revisáveis e aplicação de compostos sem remover palavras."""
import re
import unicodedata
from collections import Counter,deque

WORD_RE=re.compile(r"[^\W\d_]+(?:[_’-][^\W\d_]+)*",re.UNICODE)
FUNCTIONAL_GROUPS={
 'Artigos/determinantes':'a as o os um uma uns umas',
 'Preposições/contrações':'de da das do dos em na nas no nos por pelo pela pelos pelas para pra pro ao aos à às com sem sob sobre entre até',
 'Pronomes/demonstrativos':'esse essa esses essas este esta estes estas aquele aquela aqueles aquelas isso isto aquilo desse dessa desses dessas deste desta destes destas daquele daquela daqueles daquelas seu sua seus suas meu minha meus minhas nosso nossa nossos nossas',
 'Conjunções/relativos':'e ou que porque pois como se quando enquanto cujo cuja cujos cujas',
}
FUNCTIONAL={word:group for group,words in FUNCTIONAL_GROUPS.items() for word in words.split()}

def term_category(word):
    # Compostos confirmados (inclusive com de/da) nunca são quebrados ou descartados.
    if '_' in word:return 'Termo composto'
    return FUNCTIONAL.get(word,'Termo lexical — revisar conforme a análise')

def is_functional(word):return '_' not in word and word in FUNCTIONAL

def normalize_phrase(phrase):
    phrase=' '.join(unicodedata.normalize('NFC',phrase).lower().replace('_',' ').split())
    found=[m.group(0) for m in WORD_RE.finditer(phrase)]
    if len(found)<2 or ' '.join(found)!=phrase:
        raise ValueError('Informe duas ou mais palavras separadas por espaços, sem pontuação. Sublinhados também são aceitos como separadores.')
    return phrase

def scan_compounds(rows,min_frequency=3,max_words=5,limit=3000,progress=None):
    """Varre todos os textos; recorrência é uma sugestão, não prova semântica."""
    counts=Counter();documents=Counter()
    for doc,row in enumerate(rows):
        text=unicodedata.normalize('NFC',str(row.get('Texto',''))).lower()
        local=Counter();window=deque(maxlen=max_words);last_end=None
        for match in WORD_RE.finditer(text):
            if last_end is not None and not text[last_end:match.start()].isspace():window.clear()
            last_end=match.end();word=match.group(0);window.append(word)
            if is_functional(word) or '_' in word:continue
            seq=list(window)
            for size in range(2,len(seq)+1):
                fragment=seq[-size:]
                if is_functional(fragment[0]) or any('_' in w for w in fragment):continue
                local[tuple(fragment)]+=1
        counts.update(local);documents.update(local.keys())
        if progress:progress(int(100*(doc+1)/max(1,len(rows))))
    eligible=[(phrase,n) for phrase,n in counts.items() if n>=min_frequency]
    eligible.sort(key=lambda item:(-item[1],-len(item[0]),item[0]))
    suggestions=[dict(Termo=' '.join(phrase),Ocorrências=n,Textos=documents[phrase],Confirmado=False,Origem='Sugestão por recorrência') for phrase,n in eligible[:limit]]
    return dict(candidates=suggestions,total_candidates=len(eligible),limit=limit,min_frequency=min_frequency,max_words=max_words,texts_scanned=len(rows))

def compile_terms(phrases):
    trie={}
    for phrase in phrases:
        phrase=normalize_phrase(phrase);node=trie
        for word in phrase.split():node=node.setdefault(word,{})
        node['']=phrase.replace(' ','_')
    return trie

def apply_compounds(rows,phrases,progress=None):
    trie=compile_terms(phrases);out=[];replacements=Counter();doc_counts=Counter()
    for doc,row in enumerate(rows):
        original=unicodedata.normalize('NFC',str(row.get('Texto','')))
        matches=list(WORD_RE.finditer(original));parts=[];cursor=0;i=0;local=Counter()
        while i<len(matches):
            node=trie;j=i;best=None
            while j<len(matches):
                if j>i and not original[matches[j-1].end():matches[j].start()].isspace():break
                word=matches[j].group(0).lower()
                if word not in node:break
                node=node[word];j+=1
                if '' in node:best=(j,node[''])
            if best:
                end,label=best;parts.append(original[cursor:matches[i].start()]);parts.append(label);cursor=matches[end-1].end();local[label]+=1;i=end
            else:i+=1
        if parts:parts.append(original[cursor:]);text=''.join(parts)
        else:text=original
        out.append(dict(row,Texto=text));replacements.update(local);doc_counts.update(local.keys())
        if progress:progress(int(100*(doc+1)/max(1,len(rows))))
    return dict(rows=out,replacements=[dict(Termo=normalize_phrase(p),Forma=normalize_phrase(p).replace(' ','_'),Ocorrências=replacements[normalize_phrase(p).replace(' ','_')],Textos=doc_counts[normalize_phrase(p).replace(' ','_')]) for p in phrases],method='Compostos confirmados unidos por sublinhado; precedência do termo mais longo; sem remoção de palavras')
