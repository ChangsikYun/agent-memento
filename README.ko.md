# agent-memento — 한국어 빠른 시작

**AI 에이전트를 위한 로컬 우선 메모리와 체크포인트.**

에이전트는 한 시간은 유용하고, 다음 날 아침이면 다 잊어버립니다.
`agent-memento`는 그 기억을 평범한 Markdown과 JSONL 파일로 남깁니다.
데이터베이스도, 클라우드도, API 키도 필요 없어요.

자세한 설명은 영문 [README.md](README.md)를 봐주세요.

## 60초 시작

Python 3.9 이상만 있으면 돼요.

```sh
git clone https://github.com/ChangsikYun/agent-memento.git
cd agent-memento
python examples/mini_agent.py
```

## 사용법

```sh
# 1. 프로젝트에서 한 번만 실행
python -m memento init

# 2. 꼭 기억해야 할 것을 저장
python -m memento remember "배포는 npm run deploy로만, npm publish 금지" --kind gotcha --tag deploy --importance 5
python -m memento remember "사용자는 짧고 한국어 답변을 선호" --kind preference

# 3. 나중에 다시 찾기
python -m memento recall "배포"

# 4. 결정과 진행을 기록
python -m memento log "동시 쓰기 때문에 SQLite 대신 Postgres 선택" --kind decision
python -m memento log "인증 흐름 끝까지 동작 확인" --kind progress

# 5. 하루를 마무리하며 체크포인트 저장, 다음 세션에서 이어가기
python -m memento checkpoint --title "오늘 마무리 — 인증 완료"
python -m memento resume

# 6. 낡은 기억은 안전하게 지우기 (지운 기록은 로그에 남아요)
python -m memento recall "배포"
python -m memento forget <기억-id> --yes

# 7. 공유용 HTML 한 페이지로 내보내기
python -m memento export --title "이번 주 정리"

# 8. MCP 서버로 실행 (Claude Code / Claude Desktop 연결용)
python -m memento serve
```

## Claude Code / Claude Desktop 연결 (MCP)

`memento serve`는 표준 라이브러리만으로 동작하는 MCP 서버예요.
네트워크도, API 키도 없이 CLI와 같은 `.memento/` 파일을 써서,
에이전트가 `memento_remember`, `memento_recall`, `memento_log`,
`memento_checkpoint`, `memento_context_pack` 도구를 직접 호출할 수
있어요. MCP 호스트 설정에 이렇게 추가하세요.

```json
{
  "mcpServers": {
    "memento": {
      "command": "python",
      "args": ["-m", "memento", "serve"],
      "cwd": "/path/to/your/project"
    }
  }
}
```

## 명령어 정리

| 명령어 | 하는 일 |
|---|---|
| `init` | `.memento/` 폴더 만들기 |
| `remember "내용" [--pin]` | 사실·결정·선호·주의할 점·목표 저장 (`--pin`은 절대 안 흐려짐) |
| `recall "검색어"` | 저장한 기억에서 찾기 (id도 함께 보여줘요) |
| `log "내용"` | 결정·진행·막힌 점·질문 기록 |
| `checkpoint` | `checkpoint.md`와 `context.md` 쓰기 |
| `resume [--budget N]` | 다음 세션에 붙여넣을 맥락 묶음 출력 (토큰 예산 지정 가능) |
| `forget <id>` | 기억 하나를 지우고, 지운 사실을 로그에 남기기 |
| `export` | 공유용 HTML 한 페이지(`checkpoint.html`) 만들기 |
| `serve` | MCP 서버 실행 (Claude Code / Desktop 연결) |
| `status` | 기억과 기록 개수 확인 |

## 어디에 저장되나요?

프로젝트 안의 `.memento/` 폴더에 저장돼요. git에 커밋하면 함께
공유되고, 지우면 기억도 사라져요. 내 컴퓨터에만 두고 싶으면
`.gitignore`에 `.memento/`를 추가하세요.

## 왜 인기가 있을까요?

- 매일 겪는 고통(에이전트의 기억 상실)을 해결해요.
- 60초면 동작을 확인할 수 있어요.
- 의존성이 없어요. Python 표준 라이브러리만 써요.
- 어떤 에이전트와도 함께 쓸 수 있어요. 파일과 CLI만 있으면 되니까요.
- 검색 결과가 왜 나왔는지 설명할 수 있어요. 믿을 수 있는 도구가
  공유되는 도구예요.
