# Levantar el proyecto con tus propias cuentas

Tres niveles, de menor a mayor esfuerzo. Cada uno funciona sin el siguiente:

| Nivel | Qué obtienes | Cuentas |
|---|---|---|
| 1. Local | API + web en tu máquina, solo simulador | Ninguna |
| 2. IBM Quantum | El caso N=3 en hardware real | IBM Cloud (plan Open, gratis) |
| 3. Producción | CI/CD en GitHub, API en EC2, web en Vercel, reversión automática | GitHub, AWS, Vercel |

Herramientas: Docker, Python 3.13, Node 24, Git y, para el nivel 3, AWS CLI ≥ 2.32 y `gh`.

Las variables de entorno están descritas en [`.env.example`](.env.example) (API) y
[`web/.env.example`](web/.env.example) (web). Ningún secreto va al repositorio: `.env*` está en
`.gitignore` salvo los ejemplos.

---

## 1. Local, solo simulador

```bash
cp .env.example .env                # completa API_SECRET (openssl rand -hex 32)
docker build -t qsk-api .
docker run --rm -p 8000:8000 --env-file .env qsk-api
curl http://127.0.0.1:8000/health   # {"status":"ok",...}
```

Web, en otra terminal:

```bash
cd web
cp .env.example .env.local          # API_SECRET igual al de la API, SESSION_SECRET nuevo
npm ci
npm run -s hash                     # una vez por cuenta: pega el resultado en DEMO_ y DEVOPS_PASSWORD_HASH
npm run dev                         # http://localhost:3000
```

Las cuentas son dos: **demo** (usuario final) y **devops** (administrador). Su contraseña es la que
escribiste al generar cada hash.

Pruebas, las mismas que corre el CI:

```bash
pip install -r requirements-api.txt && python -m pytest
cd web && npm test && npm run build
```

## 2. IBM Quantum

1. Crea una cuenta en [quantum.cloud.ibm.com](https://quantum.cloud.ibm.com) y una instancia con el
   plan **Open**: 600 s de QPU cada período de 28 días, sin costo.
2. Copia el **CRN** de la instancia (empieza con `crn:v1:bluemix:public:quantum-computing:`).
3. Crea una **API key** en IBM Cloud > Manage > Access (IAM) > API keys. Se muestra una sola vez.
4. Ponlas en `.env` como `IBM_QUANTUM_API_KEY` e `IBM_QUANTUM_CRN` y reinicia el contenedor.

Desde el panel DevOps se autoriza el hardware por un tiempo y se puede revocar; sin autorización
vigente, el botón de hardware del usuario no se activa. Límites fijos en el servidor: 30 s por job,
alerta a 120 s consumidos y bloqueo si consumido + reservado + 30 s supera 300 s. Si la API no puede
leer el consumo de IBM, no envía nada.

Para probar la conexión sin la web: `python scripts/06_ibm_hardware.py` (lee las mismas variables).

## 3. Producción: GitHub + AWS + Vercel

Costo esperado: una t3.small con disco de 16 GB e IP elástica, unos pocos dólares al mes. El stack
crea un presupuesto con alertas por correo (25 USD por defecto) y apaga el servidor en la fecha
`StopAt`. Apagado, AWS sigue cobrando la IP y el disco: para dejar de pagar, borra el stack.

### 3.1 Fork y nombres

1. Haz fork del repositorio.
2. Cambia la imagen al nombre de tu usuario **en minúsculas** (GHCR no acepta mayúsculas):
   - `.github/workflows/deploy.yml`: `IMAGE: ghcr.io/<tu-usuario>/qsk-api`
   - `deploy/stack.yaml`, parámetro `Image` (o pásalo al desplegar, ver 3.3).
3. Región: el stack exige `us-east-2` porque así lo pide la organización original. Para otra región,
   borra el bloque `Rules` de `deploy/stack.yaml`, cambia `aws-region` en `deploy.yml` y pasa una
   `AmiId` de Amazon Linux 2023 x86_64 de esa región:
   `aws ssm get-parameter --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 --query Parameter.Value --output text`

### 3.2 Secretos en Parameter Store

Con la región del stack, en Systems Manager > Parameter Store, tipo **SecureString** y llave
`alias/aws/ssm`. El rol de la instancia solo puede leer `/qsk/*`:

| Nombre | Valor | Obligatorio |
|---|---|---|
| `/qsk/api-secret` | `openssl rand -hex 32` | Sí |
| `/qsk/ibm-api-key` | API key de IBM | No, sin ella solo simulador |
| `/qsk/ibm-crn` | CRN de la instancia de IBM | No |

No los pegues en la línea de comandos de una terminal compartida ni en un chat; la consola web es lo
más simple.

### 3.3 Stack de AWS

Identidad OIDC de tu repositorio (depende de la configuración del repo):

```bash
gh api repos/<usuario>/<repo>/actions/oidc/customization/sub
# use_default true  -> GitHubSubject = repo:<usuario>/<repo>:ref:refs/heads/main
# use_default false -> usa el formato que indique la respuesta
```

```bash
aws cloudformation deploy --template-file deploy/stack.yaml --stack-name qsk \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides AlertEmail=<tu-correo> GitHubRepo=<usuario>/<repo> \
    GitHubSubject=<subject> Image=ghcr.io/<usuario-en-minúsculas>/qsk-api
aws cloudformation describe-stacks --stack-name qsk --query 'Stacks[0].Outputs'
```

Si tu cuenta ya tiene un proveedor OIDC de
GitHub (`token.actions.githubusercontent.com`), el stack fallará al crearlo: borra el recurso
`GitHubOidc` de la plantilla y referencia el existente en la confianza de `DeployRole`.

El stack crea: instancia t3.small con Docker (IMDSv2, disco cifrado, solo puertos 80/443), IP
elástica, el documento SSM que despliega, el rol que GitHub asume por OIDC (sin llaves guardadas),
presupuesto con alertas por correo y la parada programada (`StopAt`, por defecto el 2026-12-25 a las 00:00 de Lima; cámbiala para tu caso). Caddy obtiene el certificado HTTPS para
`<ip-con-guiones>.sslip.io`.

### 3.4 GitHub

Variables del repositorio (Settings > Secrets and variables > Actions > Variables), con las salidas
del stack:

```bash
gh variable set AWS_DEPLOY_ROLE --body <DeployRoleArn>
gh variable set EC2_INSTANCE_ID --body <InstanceId>
gh variable set DEPLOY_DOCUMENT --body <DeployDocument>
```

Recomendado: una regla de rama para `main` que exija pull request y el check **Gates de la API**.

Primer despliegue: un push a `main` con el CI en verde lo dispara solo. Para desplegar un commit
concreto: `gh workflow run deploy.yml -f commit=<sha-de-40-caracteres>`.

Tras el primer push, el paquete `qsk-api` aparece en GitHub > Packages. Si es privado, ponlo
**público** (Package settings > Change visibility): la instancia descarga la imagen sin credenciales.

Comprueba: `curl https://<ip-con-guiones>.sslip.io/health` debe mostrar el commit desplegado. Si la
verificación falla (salud o cálculo N=3 con costo 24), el servidor vuelve solo a la versión anterior
y lo registra en el panel DevOps.

### 3.5 Vercel

1. Importa el repositorio y elige `web` como **Root Directory**.
2. Carga las variables de `web/.env.example`: `API_URL` = salida `ApiUrl`, `API_SECRET` = el mismo de
   `/qsk/api-secret`, y `SESSION_SECRET` y los dos hashes nuevos para producción.
3. Opcional: `GITHUB_REPO=<usuario>/<repo>` para que el panel muestre tu CI.

### 3.6 Apagar o borrar

```bash
aws ec2 stop-instances --instance-ids <InstanceId>      # pausa; siguen cobrando IP y disco
aws cloudformation delete-stack --stack-name qsk        # borra todo lo creado por el stack
```

Los parámetros de `/qsk/*` no son parte del stack: bórralos a mano si ya no los usas. En IBM Quantum,
revoca la API key desde IBM Cloud.

## Problemas conocidos

- **La reversión usa los archivos de despliegue de la versión que falló.** Si una rama de prueba
  sale de un `main` antiguo, al revertir la versión anterior arranca con su `compose.yaml` viejo (por
  ejemplo, sin las variables de IBM). Saca las ramas de prueba del `main` actual, o vuelve a
  desplegar el commit vigente con `workflow_dispatch`.
- **El medidor de QPU dice "Sin consulta".** Faltan `IBM_QUANTUM_API_KEY` o `IBM_QUANTUM_CRN` en el
  contenedor, o IBM no respondió. Revisa con
  `sudo docker logs qsk-api-1 --since 1h 2>&1 | grep -iE "qpu|ibm"` desde Session Manager.
