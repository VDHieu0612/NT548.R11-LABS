# BÀI TẬP THỰC HÀNH 03
> **Đề tài:** Xây dựng hệ thống giám sát cho ứng dụng microservices trên Kubernetes với Prometheus, Grafana và Alertmanager  
> **Môn học:** Công nghệ DevOps và Ứng dụng (NT548) - UIT  
> **Lớp:** NT548.R11 — Nhóm 04  

---

## 👥 PHÂN CÔNG NHIỆM VỤ THỰC HIỆN (3 THÀNH VIÊN)

| STT | Thành viên thực hiện | MSSV | Nhiệm vụ đảm nhiệm | Trạng thái |
|:---:|:---|:---:|:---|:---:|
| 1 | **Võ Duy Hiếu (Leader)** | `23520498` | - Dựng K8s Cluster với **Cilium CNI**<br>- **Câu 1 (2đ):** Triển khai `kube-prometheus-stack` bằng Helm (`values.yaml`)<br>- **Câu 2 (2đ):** Cài `cert-manager`, `ClusterIssuer` self-signed & **Cilium Ingress TLS**<br>- **Câu 3 (2đ):** Triển khai **3 Microservices** (`/metrics` HTTP) & **`ServiceMonitor`** | ✅ Hoàn thành |
| 2 | **Lê Đoàn Phúc Thanh** | `24520030` | - **Câu 4 (2đ):** Triển khai `PrometheusRule`, Alertmanager | ✅ Hoàn thành |
| 3 | **Hoàng Lê Nhật Minh** | `23520926` | - **Câu 5 (2đ):** Triển khai 2 Grafana Dashboards (JSON + ConfigMap) | ✅ Hoàn thành |

---

## 🛠️ YÊU CẦU MÔI TRƯỜNG

- **Docker Desktop** (đang chạy Linux containers)
- **kubectl** (`v1.36+`)
- **helm** (`v4.3+`)
- **kind** (`v0.33+`)
- **cilium** CLI (`v0.20+`)

---

## 📂 CẤU TRÚC THƯ MỤC LAB 3

```text
Lab3/
├── cluster/                           # Dựng K8s cluster Kind + Cilium CNI & Ingress
│   ├── kind-config.yaml               # Tắt CNI mặc định & kube-proxy, map port 8443
│   └── cilium-values.yaml             # Bật kubeProxyReplacement & Cilium Ingress Controller
├── monitoring/                        # Câu 1: Helm kube-prometheus-stack
│   ├── namespace.yaml                 # Namespace monitoring
│   ├── values.yaml                    # Cấu hình Helm release (không chứa mật khẩu/token)
│   ├── alerting/                      # Câu 4: Alert
│   │   ├── prometheus-rules.yaml      # 3 custom alert rules
│   │   └── alertmanager-config.yaml   # Slack & Email notifications
│   └── dashboards/                    # Câu 5: Grafana Dashboards
│       ├── cluster-overview.json      # Dashboard 1: Hạ tầng Kubernetes Cluster
│       ├── microservices.json         # Dashboard 2: Ứng dụng Microservices
│       └── kustomization.yaml         # Đóng gói 2 file JSON thành 2 ConfigMap
├── ingress-tls/                       # Câu 2: cert-manager & Cilium Ingress TLS
│   ├── cert-manager-bootstrap.yaml    # ClusterIssuer self-signed & Root CA
│   ├── certificates.yaml              # 3 Certificate TLS cho 3 hostname
│   └── monitoring-ingress.yaml        # 3 Ingress dùng ingressClassName: cilium
├── app/                               # Câu 3: 3 Microservices + ServiceMonitor
│   ├── src/main.py                    # 3 services (api-gateway, product-service, order-service)
│   ├── Dockerfile                     # Đóng gói image nt548-lab3/app:1.0.0
│   └── k8s/                           # namespace, deployments, services (port name: http), servicemonitor
└── README.md                          # Tài liệu hướng dẫn Lab 3
```

---

## 🚀 HƯỚNG DẪN TRIỂN KHAI (CÂU 1 & CÂU 2)

### Bước 1: Tạo Kind Cluster & Cài Cilium CNI + Ingress
```powershell
# 1. Tạo cluster tắt CNI mặc định và kube-proxy
kind create cluster --name lab3 --config Lab3/cluster/kind-config.yaml

# 2. Cài đặt Cilium CNI + Ingress Controller
helm repo add cilium https://helm.cilium.io/
helm repo update
helm upgrade --install cilium cilium/cilium --version 1.20.5 `
  --namespace kube-system `
  --values Lab3/cluster/cilium-values.yaml `
  --wait --timeout 8m

# 3. Kiểm tra trạng thái Cilium và Node
cilium status --wait
kubectl get nodes
kubectl get ingressclass cilium
```

### Bước 2: Triển khai `kube-prometheus-stack` (Câu 1)
```powershell
# 1. Tạo namespace monitoring và Secret chứa mật khẩu Grafana (không lưu trong values.yaml)
kubectl apply -f Lab3/monitoring/namespace.yaml
kubectl -n monitoring create secret generic grafana-admin-secret `
  --from-literal=admin-user=admin `
  --from-literal=admin-password='<MAT_KHAU_CUA_BAN>' `
  --dry-run=client -o yaml | kubectl apply -f -

# 2. Cài đặt kube-prometheus-stack (version 96.9.1)
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack `
  --version 96.9.1 `
  --namespace monitoring `
  --values Lab3/monitoring/values.yaml `
  --wait --timeout 10m

# 3. Kiểm tra các thành phần
helm -n monitoring list
kubectl -n monitoring get pods
```

### Bước 3: Cài `cert-manager` & Cilium Ingress TLS (Câu 2)
```powershell
# 1. Cài cert-manager (version v1.22.0)
helm repo add jetstack https://charts.jetstack.io
helm repo update
helm upgrade --install cert-manager jetstack/cert-manager `
  --version v1.22.0 `
  --namespace cert-manager --create-namespace `
  --set crds.enabled=true --wait --timeout 8m

# 2. Tạo ClusterIssuer self-signed & Root CA
kubectl apply -f Lab3/ingress-tls/cert-manager-bootstrap.yaml
kubectl -n cert-manager wait certificate/lab3-root-ca --for=condition=Ready --timeout=3m
kubectl wait clusterissuer/lab3-ca --for=condition=Ready --timeout=3m

# 3. Cấp 3 chứng chỉ TLS và tạo 3 Ingress (ingressClassName: cilium)
kubectl apply -f Lab3/ingress-tls/certificates.yaml
kubectl -n monitoring wait certificate/prometheus-tls certificate/alertmanager-tls certificate/grafana-tls --for=condition=Ready --timeout=3m
kubectl apply -f Lab3/ingress-tls/monitoring-ingress.yaml

# 4. Kiểm tra kết quả
kubectl -n monitoring get certificate,ingress
```

### Bước 4: Kiểm tra truy cập HTTPS (3 hostname)
- `https://prometheus.lab3.local:8443`
- `https://alertmanager.lab3.local:8443`
- `https://grafana.lab3.local:8443`

```powershell
# Kiểm tra nhanh bằng curl (trỏ về 127.0.0.1:8443)
$rootCert = kubectl -n cert-manager get secret lab3-root-ca -o "jsonpath={.data.tls\.crt}"
[IO.File]::WriteAllBytes("$env:TEMP\lab3-root-ca.crt", [Convert]::FromBase64String($rootCert))

curl.exe --fail --ssl-revoke-best-effort --cacert "$env:TEMP\lab3-root-ca.crt" --resolve "prometheus.lab3.local:8443:127.0.0.1" "https://prometheus.lab3.local:8443/-/ready"
curl.exe --fail --ssl-revoke-best-effort --cacert "$env:TEMP\lab3-root-ca.crt" --resolve "alertmanager.lab3.local:8443:127.0.0.1" "https://alertmanager.lab3.local:8443/-/ready"
curl.exe --fail --ssl-revoke-best-effort --cacert "$env:TEMP\lab3-root-ca.crt" --resolve "grafana.lab3.local:8443:127.0.0.1" "https://grafana.lab3.local:8443/api/health"
```
*(Để mở trên trình duyệt, thêm 3 dòng `127.0.0.1 prometheus.lab3.local`, `127.0.0.1 alertmanager.lab3.local`, `127.0.0.1 grafana.lab3.local` vào `C:\Windows\System32\drivers\etc\hosts`).*

### Bước 5: Triển khai 3 Microservices & `ServiceMonitor` (Câu 3)
```powershell
# 1. Build image và nạp vào Kind cluster
docker build -t nt548-lab3/app:1.0.0 Lab3/app
kind load docker-image nt548-lab3/app:1.0.0 --name lab3

# 2. Deploy ứng dụng và ServiceMonitor vào namespace demo-app
kubectl apply -f Lab3/app/k8s/namespace.yaml
kubectl apply -f Lab3/app/k8s/
kubectl -n demo-app rollout status deploy/api-gateway deploy/product-service deploy/order-service --timeout=3m

# 3. Kiểm tra Pod, Service, ServiceMonitor và /metrics
kubectl -n demo-app get pods,svc,servicemonitor
kubectl get --raw "/api/v1/namespaces/demo-app/services/api-gateway:http/proxy/api/products" | Out-Null
kubectl get --raw "/api/v1/namespaces/demo-app/services/api-gateway:http/proxy/api/orders" | Out-Null
kubectl get --raw "/api/v1/namespaces/demo-app/services/api-gateway:http/proxy/metrics" | Select-String "http_request" | Select-Object -First 15
```
Sau đó mở `https://prometheus.lab3.local:8443/targets` (hoặc truy vấn `up{namespace="demo-app"}`) để xác nhận cả 5/5 targets đều ở trạng thái **`UP`**.

## 🚀 HƯỚNG DẪN TRIỂN KHAI (CÂU 4)

### Bước 6: Triển khai PrometheusRule

Xây dựng 3 quy tắc cảnh báo tùy chỉnh cho ứng dụng microservices:

| Alert Rule | Điều kiện kích hoạt | Severity | Duration |
|---|---|---|---|
| Lab3AppUnavailable | Deployment không còn replica khả dụng | critical | 30s |
| Lab3HighErrorRate | Tỷ lệ HTTP 5xx vượt 10% | critical | 30s |
| Lab3HighLatency | P95 latency vượt 500 ms | warning | 30s |

```cmd
kubectl apply -f Lab3/monitoring/alerting/prometheus-rules.yaml
kubectl get prometheusrule -n demo-app
```

Truy cập https://prometheus.lab3.local:8443/alerts và kiểm tra nhóm
`lab3.microservices` chứa đầy đủ 3 alert rule.

### Bước 7: Cấu hình Slack và Email

#### 7.1. Slack Incoming Webhook

1. Tạo Slack Workspace và channel `#lab3-alerts`.
2. Truy cập https://api.slack.com/apps.
3. Tạo Slack App và bật Incoming Webhooks.
4. Chọn Add New Webhook to Workspace và cấp quyền cho channel.
5. Lưu lại Webhook URL.

#### 7.2. Gmail SMTP

1. Bật xác minh hai bước cho tài khoản Google.
2. Truy cập https://myaccount.google.com/apppasswords.
3. Tạo App Password dành riêng cho Alertmanager.

SMTP sử dụng `smtp.gmail.com:587` với TLS.

#### 7.3. Tạo Kubernetes Secret

Sử dụng Python để nhập thông tin xác thực mà không ghi trực tiếp
chúng vào lịch sử lệnh:

```cmd
python -c "import getpass,json,subprocess; s={'apiVersion':'v1','kind':'Secret','metadata':{'name':'lab3-alert-secrets','namespace':'demo-app'},'type':'Opaque','stringData':{'slack-webhook':getpass.getpass('Slack Webhook: '),'smtp-password':getpass.getpass('Gmail App Password: ').replace(' ','')}}; subprocess.run(['kubectl','apply','--server-side','-f','-'],input=json.dumps(s),text=True,check=True)"
```

Kiểm tra Secret:

```cmd
kubectl describe secret lab3-alert-secrets -n demo-app
```

> Không lưu Slack Webhook URL, Gmail App Password hoặc mật khẩu
> Grafana trực tiếp trong mã nguồn hay values.yaml.

### Bước 8: Triển khai AlertmanagerConfig

Cập nhật địa chỉ Email gửi, Email nhận và Slack channel trong file
`Lab3/monitoring/alerting/alertmanager-config.yaml`.

```cmd
kubectl apply -f Lab3/monitoring/alerting/alertmanager-config.yaml
```

Cập nhật Helm release để Alertmanager nhận diện cấu hình mới:

```cmd
helm upgrade monitoring prometheus-community/kube-prometheus-stack --version 96.9.1 --namespace monitoring --values Lab3/monitoring/values.yaml --wait --timeout 10m
```

Kiểm tra:

```cmd
kubectl get alertmanagerconfig -n demo-app
kubectl get pods -n monitoring
helm list -n monitoring
```

Truy cập https://alertmanager.lab3.local:8443/#/status để kiểm tra
cấu hình Alertmanager.

### Bước 9: Kiểm thử cảnh báo

#### 9.1. Application Unavailable

Mô phỏng tình trạng order-service ngừng hoạt động:

```cmd
kubectl scale deployment order-service --replicas=0 -n demo-app
```

Chờ cảnh báo `Lab3AppUnavailable` chuyển sang Firing và kiểm tra
thông báo trên Slack, Email.

Khôi phục service:

```cmd
kubectl scale deployment order-service --replicas=1 -n demo-app
kubectl rollout status deployment/order-service -n demo-app
```

#### 9.2. High Error Rate

Mở terminal thứ nhất để port-forward API Gateway:

```cmd
kubectl port-forward svc/api-gateway 8080:8080 -n demo-app
```

Mở terminal thứ hai và tạo liên tục HTTP request lỗi:

```cmd
for /L %i in (1,1,180) do @(curl.exe -s http://localhost:8080/api/error & timeout /t 1 /nobreak >nul)
```

Kiểm tra cảnh báo `Lab3HighErrorRate` chuyển sang Firing.

#### 9.3. High Latency

Tiếp tục sử dụng port-forward từ bước trước:

```cmd
for /L %i in (1,1,180) do @(curl.exe -s http://localhost:8080/api/slow & timeout /t 1 /nobreak >nul)
```

Kiểm tra cảnh báo `Lab3HighLatency` chuyển sang Firing.

### Bước 10: Kiểm tra kết quả

- Prometheus: https://prometheus.lab3.local:8443/alerts
- Alertmanager: https://alertmanager.lab3.local:8443
- Slack: Channel `#lab3-alerts`.
- Email: Hộp thư đã cấu hình trong AlertmanagerConfig.

Kết quả cần đạt:

- Cả 3 custom alert rule được Prometheus nhận diện.
- Các alert chuyển từ Inactive sang Pending và Firing khi xảy ra lỗi.
- Alertmanager gửi thông báo thành công qua Slack và Email.
- Alert trở về Inactive sau khi khắc phục sự cố.
- Thông báo Resolved được gửi đến người quản trị.

### Bước 11: Dọn dẹp sau kiểm thử

Dừng port-forward và các tác vụ tạo request bằng Ctrl + C.

Khôi phục trạng thái ứng dụng:

```cmd
kubectl scale deployment api-gateway --replicas=2 -n demo-app
kubectl scale deployment product-service --replicas=2 -n demo-app
kubectl scale deployment order-service --replicas=1 -n demo-app
kubectl get pods -n demo-app
```

Tạm dừng toàn bộ Kind Cluster khi không sử dụng:

```cmd
docker stop lab3-control-plane
```

Khởi động lại cluster khi cần:

```cmd
docker start lab3-control-plane
kubectl get nodes
kubectl get pods -A
```

## 🚀 HƯỚNG DẪN TRIỂN KHAI (CÂU 5)

Hai dashboard được lưu dạng JSON và đóng gói thành ConfigMap có label `grafana_dashboard: "1"`. Sidecar của Grafana (đã bật trong `monitoring/values.yaml`) tự phát hiện ConfigMap và nạp dashboard, không cần import thủ công.

| Dashboard | Nội dung | Bộ lọc |
|---|---|---|
| **NT548 Lab 3 - Hạ tầng Kubernetes Cluster** | Node Ready, trạng thái pod, CPU, bộ nhớ, ổ đĩa, mạng, tài nguyên theo namespace, container khởi động lại | Node, Namespace |
| **NT548 Lab 3 - Ứng dụng Microservices** | Service sẵn sàng, target UP, request/s, tỷ lệ lỗi 5xx, độ trễ P50/P95/P99, thống kê theo endpoint, replica, CPU và bộ nhớ so với limit | Service |

Biểu đồ tỷ lệ lỗi và độ trễ P95 theo endpoint dùng cùng công thức và ngưỡng với `Lab3HighErrorRate` và `Lab3HighLatency` ở Câu 4. Thời điểm cảnh báo firing được đánh dấu trên các biểu đồ của dashboard Microservices.

### Bước 12: Triển khai 2 dashboard
Chạy tại thư mục gốc của repository:

```powershell
kubectl apply -k Lab3/monitoring/dashboards
kubectl -n monitoring get configmap -l app.kubernetes.io/part-of=lab3-monitoring

# Xác nhận sidecar đã ghi 2 file dashboard
kubectl -n monitoring logs deploy/monitoring-grafana -c grafana-sc-dashboard --tail=20
```

Đăng nhập Grafana bằng tài khoản trong Secret `grafana-admin-secret`, rồi mở:
- `https://grafana.lab3.local:8443/d/nt548-lab3-cluster`
- `https://grafana.lab3.local:8443/d/nt548-lab3-microservices`

### Bước 13: Tạo traffic và kiểm tra dashboard
Mở terminal thứ nhất:

```powershell
kubectl -n demo-app port-forward svc/api-gateway 8088:8080
```

Mở terminal thứ hai, tạo traffic trong khoảng 3 phút, gồm request bình thường, chậm và lỗi:

```powershell
1..180 | ForEach-Object {
  foreach ($path in "products", "orders", "slow", "error") {
    curl.exe -s -o NUL "http://localhost:8088/api/$path"
  }
  Start-Sleep -Milliseconds 500
}
```

Kết quả cần đạt trên dashboard Microservices:
- **Service sẵn sàng** là 3 và **Target UP** là 5.
- **Tỷ lệ lỗi 5xx** của `api-gateway` vượt đường ngưỡng 10%.
- **Độ trễ P95** của `/api/slow` vượt đường ngưỡng 500 ms.
- **Cảnh báo đang firing** tăng lên sau khi vượt ngưỡng liên tục 30 giây.

### Cập nhật dashboard
Dashboard nạp từ ConfigMap không lưu trực tiếp được trên giao diện. Sau khi chỉnh thử, export JSON, ghi đè file tương ứng trong `Lab3/monitoring/dashboards/` và chạy lại lệnh `kubectl apply -k`.
