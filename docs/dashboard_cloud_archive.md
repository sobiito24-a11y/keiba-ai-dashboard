# 管理者専用 .keiba クラウド保管（試験運用）

既存の「保存した予想を開く」「新規一括予想」はそのまま。新しい「クラウド保管（管理者）」は明示設定がある場合のみ動作する。**初期状態ではDB未接続で、共有公開はしない。**

## 運用
1. 管理者キーでログインし、開催日の .keiba を1回登録。
2. 保管一覧から開催データを選択。次のセッションでも再アップロード不要。
3. レースを選び、従来の簡易・一括更新ボタンを押す。取得済み参考データが変わったレースのみDBに保存する。今日の自動オッズ更新で新規観測が得られた場合も保存する。実データが取得できないときは欠損を勝手に補わない。
4. 原本はバイト単位で保持し、同一ファイルの再登録は重複しない。更新はレースごとの圧縮データとして保持し、古い端末から同じレースを上書きしようとすると開き直しを案内する。既存の正式予想・出走馬・予想テーブルの改変を検知した場合も保存しない。
5. DB障害時は画面上のデータから従来どおり.keibaをダウンロードできる。

予想の再計算や公開アカウント・課金・配信はこの段階では行わない。クラウド側への保存は管理者アクセスに限定し、外部サービスへ配信しない。過去の発走後取得情報と当初の予想を混同しない。

## 本番接続（1回のみ）
- 専用のPostgreSQL DB（例：Supabase）を用意する。既存研究DBと共用しない。Supabaseは接続方式・利用プラン・保管容量を確認してから設定する。
- DBユーザーには専用DB内のスキーマ作成・テーブル作成・SELECT/INSERT/UPDATE権限を付与。秘密の接続先をGitHubに置かない。
- 管理者キーは再利用パスワードではなく、例えば `python -c "import secrets,hashlib; k=secrets.token_urlsafe(32); print('管理者キー:',k);print('SHA256:',hashlib.sha256(k.encode()).hexdigest())"` で作る。このコマンドは管理者の信頼済み端末で実行。キーはパスワード管理アプリ等に保管し、公開しない。
- Streamlit のアプリ設定 **Secrets**（または実行環境変数）に次のトップレベル項目を設定。以下はダミー例であり、そのまま使用不可。

```toml
KEIBA_ARCHIVE_POSTGRES_DSN = "postgresql://専用DBユーザー:パスワード@ホスト:ポート/データベース"
KEIBA_ARCHIVE_ADMIN_SHA256 = "上記で生成した64桁のSHA256"
```

接続時はTLS証明書検証 `verify-full` を強制する。Supabaseホストでは公式ダッシュボードから取得した公開CA証明書（Supabase Root 2021 CA、2026-12-24確認、SHA256 fingerprint 807025AD50D4ED219D2C9C7D299C004F824EB00CF7F65AFEF607D07B72E6CAFA）を既定で使用する。他のDBのCAが必要な場合はDSNにサービスの正規の `sslrootcert` を指定する。DBを公開しない。専用の `keiba_owner_archive_v1` スキーマでテーブルを作成し、PUBLICへの権限を取り消し、RLSを有効にする。SupabaseのData APIにこの追加スキーマを公開しない。DBユーザー・管理者キーはGitHub・URL・チャットに貼らない。

管理者ページ：`?ka_cloud=1`。管理者キーは新しいセッションで再入力する。ログアウト時は私有データのセッションを消去する。キーを変更する際はハッシュを差し替え、アプリを再起動。将来の一般向け機能は、生データを公開せず、商用利用条件を確認した項目のみ別の閲覧専用データ・認証モデルで実装する。

### 容量・試験時の制限
原本は1ファイル50MiBまで。レース更新は最大24MiBのJSONをgzip圧縮。保管一覧は最近の1000件まで。クラウドプラン容量とバックアップを運営前に確認する。現在の無料Streamlit実行ディスクは永続保管先として扱わない。

### ローカル開発
`KEIBA_ARCHIVE_LOCAL_TEST=1` と `KEIBA_ARCHIVE_LOCAL_SQLITE` に明示的な絶対パスを設定し、同じ管理者キーSHA256で動作検証できる。本番環境ではこのローカルモードを使用しない。

参考: https://docs.streamlit.io/develop/concepts/connections/connecting-to-data ・ https://docs.streamlit.io/develop/tutorials/databases/postgresql ・ https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management
