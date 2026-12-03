# クラス研究DBの永続ジャーナル（2026.12.03-34）

一括更新から得た照合済みの観測を保存する。現行SABCD、指数、正式印は変更しない。SQLite/PostgreSQLは同じ観測ハッシュを主キーにし、再試行を重複除外する。成功はコミット完了後のみ表示する。公開アプリの再起動で消えるセッションは失敗時の予備。

## ローカルWindows・永続ボリューム
所有者専用環境で KEIBA_CLASS_ARCHIVE_OWNER_MODE=1 と KEIBA_CLASS_ARCHIVE_SQLITE=<既存の絶対パス class_index.sqlite3> を環境変数に設定し起動。既存DBには keiba_class_archive_journal 表だけを追加し、observations/baselinesは書換えない。指定先が永続ディスクであることは管理者が確認する。公開Streamlitの一時ディスクを指定しない。

## 外部PostgreSQL
アクセス制御された所有者専用のアプリで KEIBA_CLASS_ARCHIVE_OWNER_MODE=1 と KEIBA_CLASS_ARCHIVE_POSTGRES_DSN を環境変数またはトップレベルのStreamlit Secretsに設定。TLS verify-full、接続5秒、SQL10秒、ロック5秒。証明書検証設定が必要。初回は専用DB/スキーマでテーブル作成・INSERT権限が必要。DB接続情報をリポジトリにコミットしない。公開・無認証のアプリで共有永続DBを有効にしない。現時点で実際のDB契約・接続先は未設定。

## DB同期
所有者が同じ設定で python -m core.class_archive_store --export keiba_class_observations.json を実行。既存ファイルへの上書きなし。生成したJSONを既存build_class_db.pyで取り込み、観測日より後のas-ofで基準を再生成する。ローカルv3の同期オプションでは既存SQLite内のジャーナルを直接読み込める。PostgreSQLへの保存と基準更新は別処理。通常UIに全ユーザーのDBを読み出す機能は追加していない。

未接続・障害時はセッション内の差分ダウンロードを利用する。本番の外部DB接続、再起動をまたぐ実環境試験、指数定義の全面一致は未確認。
