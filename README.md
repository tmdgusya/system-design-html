# system-design-html

에이전트가 쓴 시스템 설계서를 **표지, 목차, 번호 붙은 절과 그림이 있는 HTML 한 파일**로 만드는 스킬입니다.
An agent skill that turns a Markdown system design doc into a single printable HTML file.

![예제 설계서](examples/thumbnail-service.png)

- Mermaid 그림을 문서 안에 미리 그려 넣어, 인터넷 없이 파일 하나로 열립니다.
- 가로 넘침, 너무 작은 그림 글자, 깨진 문서 안 링크를 검사합니다. 그림 문법이 틀리면 만들지 않고 틀린 줄을 알려 줍니다.
- 항상 밝은 화면이고 A4 인쇄에 맞습니다.

예제: [원본 Markdown](examples/thumbnail-service.md) · [결과 HTML](examples/thumbnail-service.html)

## 설치

**Deepwork**: 대화에 아래처럼 말합니다.

> https://github.com/tmdgusya/system-design-html/tree/main/skills/system-design-html 스킬 설치해줘

**Claude Code**

```bash
git clone https://github.com/tmdgusya/system-design-html
mkdir -p ~/.claude/skills
cp -r system-design-html/skills/system-design-html ~/.claude/skills/
```

`SKILL.md` 를 읽는 다른 에이전트도 `skills/system-design-html` 폴더를 그 에이전트의 스킬 폴더에 복사하면 됩니다.

## 필요한 것

- Python 3.9 이상(추가 패키지 없음)
- Chromium 또는 Chrome
- 그림이 있으면 Mermaid. 작업 폴더에서 한 번 설치합니다: `npm install --prefix .tmp/mermaid mermaid@12.2.0`
- 화면 캡처(`--shots`)를 쓰면 ImageMagick

## 쓰기

에이전트에게 "결제 시스템 설계서를 HTML 로 만들어줘"처럼 말합니다. 직접 돌릴 수도 있습니다.

```bash
python3 skills/system-design-html/scripts/render.py examples/thumbnail-service.md out.html
```

Linux 에서만 시험했습니다. macOS 와 Windows 에서 문제가 있으면 이슈로 알려 주세요.

## 라이선스

[MIT](LICENSE)
