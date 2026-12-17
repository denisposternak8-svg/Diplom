"""Поиск по единому справочнику с сохранением происхождения карточек."""
import hashlib
import json
import re
from pathlib import Path

import numpy as np
from .validation import aliases, name_quote, lemma, tokens

FILE = Path(__file__).with_name('catalog.json')
def load_catalog():
    return json.loads(FILE.read_text(encoding='utf8'))['cards'], {}
class UnifiedRetriever:
    def __init__(self, embedding_model):
        from sentence_transformers import SentenceTransformer
        self.cards, _ = load_catalog()
        self.ids = list(self.cards)
        self.embedder = SentenceTransformer(embedding_model,device='cpu',local_files_only=True)
        fingerprint = hashlib.sha256(json.dumps(self.cards, ensure_ascii=False).encode()).hexdigest()[:16]
        cache = Path(__file__).parent / f"e5_{fingerprint}.npy"
        if cache.exists():
            self.vectors = np.load(cache, allow_pickle=False)
        else:
            texts = ["passage: " + c["name"] + ". " + c["definition"] + " " + c["features"] for c in self.cards.values()]
            self.vectors = self.embedder.encode(texts, batch_size=16, normalize_embeddings=True,
                                                show_progress_bar=True)
            np.save(cache, self.vectors)
        assert len(self.vectors) == len(self.ids)

def normalize_title(text):
    return re.sub(r"[^а-яa-z0-9]+", "", text.casefold().replace("ё", "е"))


def names(card):
    return [a for a in dict.fromkeys(aliases(card["name"]) + card.get("aliases", [])) if len(tokens(a)) >= 2]


def augment_source(source, full_text, cards, max_extra=2400):
    """Find explicit catalogue names throughout original description, then add
    up to a few compact neighbouring sentences to the comparable v09 input."""
    phrases = {}
    for card in cards.values():
        for name in names(card):
            ts = tuple(lemma(t.group()) for t in tokens(name))
            if len(ts)>=2:
                phrases.setdefault(ts[0],set()).add(ts)
    selected = " ".join(source["sentences"].values())
    result = {"sentences":dict(source["sentences"]), "paragraphs":dict(source["paragraphs"])}
    ranked = []
    for para in full_text.split("\n\n"):
        sentences = re.split(r"(?<=[.!?])\s+(?=[А-ЯЁA-Z0-9])",para)
        for i,s in enumerate(sentences):
            ts = [lemma(t.group()) for t in tokens(s)]
            matches = {phrase for j,t in enumerate(ts) for phrase in phrases.get(t,[]) if tuple(ts[j:j+len(phrase)])==phrase}
            if not matches or s in selected:
                continue
            score = max(len(p) for p in matches) + sum("эффект" in p or "электрокапиллярный" in p for p in matches)
            ranked.append((score, s, sentences[max(0,i-1):i+2]))
    used = 0
    for _,sentence,group in sorted(ranked,key=lambda x:-x[0]):
        if sentence in result["sentences"].values():
            continue
        extra = [s for s in group if s.strip() and s not in result["sentences"].values()]
        length = sum(map(len,extra))
        if not extra or used+length>max_extra:
            continue
        ids=[]
        for s in extra:
            i = len(result["sentences"])+1
            result["sentences"][str(i)] = s
            ids.append(i)
        result["paragraphs"]["дополнение."+str(ids[0])] = ids
        used+=length
    return result


ANALOG = re.compile(r"\b(?:известен|известна|известно|известны|известный|прототип[а-я]*|аналог[а-я]*)\b", re.I)
APPLICATION = re.compile(r"\b(?:предлагаем[а-я]*|заявляем[а-я]*|настоящее изобретение|согласно изобретению|в данном изобретении)\b", re.I)
NEGATIVE = re.compile(r"\b(?:нежелательн[а-я]*|недостат[а-я]*|вредн[а-я]*|паразитн[а-я]*)\b", re.I)
PHYSICAL_CHANGE = re.compile(r"измен|возник|увелич|уменьш|сниж|повыш|поворот|вращ|отраж|прелом|поглощ|выдел|выталки|индуц|преобраз|разлага|завис|нагрев|охлаж|деформ|сжим|расшир", re.I)
PHYSICAL_TERM = re.compile(r"температур|давлен|свет|поляризац|магнит|электр|ток|тепл|луч|волна|сопротивлен|вязкост|плотност|сил[ауые]|напряж|заряд|пол[еяю]|излучен", re.I)
