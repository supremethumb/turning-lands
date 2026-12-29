# 팁의 장부

모바일 게임 **별자리 디펜스**(The Turning Lands)의 세계를 그림과 함께 적어 두는 사이트입니다. 게임 속 조수 팁이 다섯 땅을 다니며 본 것과 들은 것을 적은 장부라는 틀로, 별자리와 인물과 짐승과 소문을 하나씩 쌓아 갑니다. 다른 게임이 생기면 같은 자리에 더할 수 있게 만들었습니다(`content/games`). 게임이 시작되기 전까지의 일만 적습니다.

사이트 주소: https://supremethumb.github.io/turning-lands/

![다섯 땅](assets/map/world.png)

## 누가 무엇을 했나

| 일 | 누가 |
| --- | --- |
| 세계관, 무엇을 싣고 무엇을 감출지, 마지막 판단 | supreme thumb |
| 사이트 코드, 글 초안, 움직이는 픽셀 그림 | Claude |
| 그림 | Google Gemini로 만들고 게임에 맞게 다듬음 |

직접 정한 것: 개발 이야기는 [블로그](https://supremethumb.github.io/00_lab/projects/turning-lands/)에 두고 세계 이야기는 따로 떼어 쌓기, 스포일러 없이 쓰기, 게임 속 움직임을 그대로 보여 주기, 설명보다 인물과 그림을 앞에 두기.

## 만들어 보기

```
pip install -r requirements.txt
python3 build.py
python3 tools/check.py
```

`dist/index.html`을 열면 됩니다. 글을 더하는 법은 [AGENTS.md](AGENTS.md)에 있습니다.

## 저작권

글, 그림, 게임 자료: Copyright by supreme thumb. 허락 없이 가져다 쓸 수 없습니다. 다른 사람이 만든 것은 [NOTICE.md](NOTICE.md)에 적었습니다.
