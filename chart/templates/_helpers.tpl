{{- define "ltx.name" -}}ltx-comfyui{{- end -}}

{{- define "ltx.fullname" -}}{{ .Release.Name | trunc 50 | trimSuffix "-" }}{{- end -}}

{{- define "ltx.selectorLabels" -}}
app.kubernetes.io/name: {{ include "ltx.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "ltx.labels" -}}
{{ include "ltx.selectorLabels" . }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version }}
{{- end -}}

{{/* The image, by digest only. */}}
{{- define "ltx.image" -}}
{{- $repo := required "image.repository is required (README step 1)" .Values.image.repository -}}
{{- $digest := required "image.digest is required: deploy by digest (README step 1)" .Values.image.digest -}}
{{- if not (regexMatch "^sha256:[a-f0-9]{64}$" $digest) -}}
{{- fail "image.digest must be sha256:<64 hex>" -}}
{{- end -}}
{{- printf "%s@%s" $repo $digest -}}
{{- end -}}
