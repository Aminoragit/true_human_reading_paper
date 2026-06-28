# THR 논문 — arXiv 투고 패키지

이 디렉터리는 THR(True Human Reading) 논문의 **arXiv 제출용 LaTeX 소스 일체**다.
arXiv는 Markdown을 받지 않고 LaTeX 소스를 서버에서 컴파일하므로, 아래 소스를
업로드하면 된다.

## 구성 파일
| 파일 | 설명 | 컴파일 엔진 |
|---|---|---|
| `thr_en.tex` | 영문 메인 (arXiv 주 투고본) | **pdfLaTeX** |
| `thr_kr.tex` | 국문 메인 | **XeLaTeX** (kotex 필요) |
| `fig_tikz_en.tex` | fig01~fig10 TikZ 정의 (영문 라벨) | — |
| `fig_tikz_kr.tex` | fig01~fig10 TikZ 정의 (국문 라벨) | — |
| `refs.bib` | 참고문헌 BibTeX (보조; 본문은 thebibliography 내장) | — |
| `figures/exp_*.png` | 실험 그림 4종(그림 11~14) | — |

> 그림 14개 = TikZ 10개(fig01~10) + PNG 4개(exp\_\*). TikZ는 메인에서 `\input`으로
> 삽입되며 별도 이미지 파일이 필요 없다.

## 정적 검증 결과 (이미 통과)
- 인용 키 8개 ↔ `\bibitem` 8개 전부 매칭, 미싱/미사용 없음
- 그림 14개(EN/KR 동일), `\includegraphics` 참조 PNG 4개 모두 존재
- 중괄호 균형 0, `\begin`/`\end` 41/41 짝 일치
- 본문 section 11개

## 로컬 컴파일 (선택)
현재 이 PC에는 LaTeX/pandoc이 설치돼 있지 않다. 로컬에서 PDF를 만들려면:

```bash
# 영문 (pdfLaTeX, 2회 — 참조/인용 해소)
pdflatex thr_en && pdflatex thr_en

# 국문 (XeLaTeX + kotex, 2회)
xelatex thr_kr && xelatex thr_kr
```

설치가 없으면 **Overleaf**(설치 불필요)가 가장 쉽다:
1. overleaf.com → New Project → Upload Project → 이 `arxiv/` 폴더를 ZIP으로 업로드.
2. 메뉴 → Compiler: `thr_en`은 **pdfLaTeX**, `thr_kr`은 **XeLaTeX** 선택.
3. Main document를 각각 지정 후 Recompile → PDF 미리보기.

## arXiv 제출 절차 (사용자 직접 수행)
arXiv 제출은 **계정·인증이 필요해 대리 수행 불가**. 아래 단계로 진행:

1. **계정**: arxiv.org 가입 (기관 이메일 권장).
2. **Endorsement**: 첫 투고이면 카테고리 endorsement가 필요할 수 있음. 기존 arXiv
   저자(공저자/지인)에게 endorse 요청. 저자가 단독(최석원)이고 첫 cs 투고면 특히 확인.
3. **카테고리**: 주 **cs.CV**(Computer Vision) + 교차 **cs.CL**, **cs.IR** 권장.
4. **업로드**: `thr_en.tex` + `fig_tikz_en.tex` + `figures/` 를 ZIP으로 묶어 업로드
   (arXiv가 서버에서 pdfLaTeX 컴파일). 국문본을 함께 올리려면 별도 제출 또는 부록 처리.
   - arXiv 기본 엔진은 pdfLaTeX이므로 **영문본(thr\_en) 우선** 제출이 안전.
   - 국문본(XeLaTeX/kotex)은 arXiv에서 엔진/폰트 제약이 있을 수 있어, PDF로 변환해
     ancillary 파일로 첨부하거나 별도 보관 권장.
5. **라이선스**: 제출 시 선택(arXiv perpetual 또는 CC BY 4.0 등). 후속 학회 투고
   계획이면 dual-submission 정책 확인.
6. **검토·공개**: 업로드 후 arXiv가 PDF를 컴파일 → 미리보기 확인 → 제출. moderation
   후 보통 1영업일 내 공개. **공개 후 철회 불가**, v2 갱신만 가능.

## ⚠️ 게시 URL 안내
arXiv URL(`https://arxiv.org/abs/XXXX.XXXXX`)은 **사용자가 위 5단계를 직접 완료해야**
발급된다. 본 작업(자동화 에이전트)은 arXiv 계정·인증·endorsement에 접근할 수 없어
실제 게시와 URL 생성을 대행할 수 없다. 제출 완료 시 arXiv가 이메일로 식별자(arXiv ID)와
abs 페이지 URL을 보내준다.
