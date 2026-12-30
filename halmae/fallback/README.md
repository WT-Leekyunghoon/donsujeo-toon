# 예비 글 (자동 게시 안 됨)
게시 시각까지 그날 글이 큐에 없을 때만 복사해서 쓴다. 숫자·시세가 없어 아무 날이나 쓸 수 있다.
- 서울할매: `halmae/fallback/<날짜>-<슬롯>.txt` 우선, 없으면 `any-*-<슬롯>.txt` → `halmae/queue/<날짜>/<슬롯>.txt`
- 하마툰: `queue/fallback/<날짜>-2100.json` 우선, 없으면 `any-*-2100.json` → `queue/daily/<날짜>/2100.json`
- 쓴 파일은 여기서 지우고 새 예비 글을 채워 둔다. 쉬는 날에는 첫 줄 규칙(persona.md)에 맞춰 고친다.
