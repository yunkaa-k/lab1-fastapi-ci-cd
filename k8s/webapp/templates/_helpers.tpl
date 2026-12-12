{{- define "webapp.dbEnv" -}}
- name: POSTGRES_PASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ .Values.database.secretName | quote }}
      key: password
- name: POSTGRES_HOST
  value: {{ printf "%s-db" .Release.Name | quote }}
- name: POSTGRES_PORT
  value: {{ .Values.database.port | toString | quote }}
- name: POSTGRES_USER
  value: {{ .Values.database.user | quote }}
- name: POSTGRES_DB
  value: {{ .Values.database.name | quote }}
{{- end }}
