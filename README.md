# AWS Terraform Foundation

Infrastructure AWS multi-AZ décrite avec Terraform : un VPC, un Application Load Balancer et un groupe Auto Scaling d'instances nginx, avec un état distant chiffré et verrouillé dans S3.

L'architecture évite volontairement la NAT gateway pour limiter les coûts. Les instances restent protégées par des security groups chaînés.

## Sommaire

- [Architecture](#architecture)
- [Structure du dépôt](#structure-du-dépôt)
- [Prérequis](#prérequis)
- [Déploiement](#déploiement)
- [Configuration](#configuration)
- [Exploitation](#exploitation)
- [Choix de conception](#choix-de-conception)
- [Coûts](#coûts)
- [Destruction](#destruction)
- [Dépannage](#dépannage)
- [Limites et évolutions possibles](#limites-et-évolutions-possibles)
- [Conventions](#conventions)

## Architecture

```mermaid
flowchart TB
    user([Internet]) -->|HTTP 80| igw[Internet Gateway]
    igw --> alb[Application Load Balancer]

    subgraph vpc["VPC 10.0.0.0/16"]
        alb
        subgraph az1["AZ 1"]
            pub1["Subnet public 10.0.0.0/24<br/>instance nginx"]
            priv1["Subnet privé 10.0.10.0/24<br/>inutilisé"]
        end
        subgraph az2["AZ 2"]
            pub2["Subnet public 10.0.1.0/24<br/>instance nginx"]
            priv2["Subnet privé 10.0.11.0/24<br/>inutilisé"]
        end
        s3ep[Endpoint gateway S3]
    end

    alb -->|HTTP 80| pub1
    alb -->|HTTP 80| pub2
```

| Composant | Rôle |
|---|---|
| **VPC** | Réseau `10.0.0.0/16`, réparti sur les deux premières zones de disponibilité de la région |
| **Subnets publics** | Hébergent l'ALB et les instances ; route par défaut vers l'Internet Gateway |
| **Subnets privés** | Sans route vers Internet, réservés à un usage futur |
| **Endpoint S3** | De type gateway, gratuit ; le trafic S3 de la région ne passe pas par l'Internet Gateway |
| **ALB** | Point d'entrée HTTP sur le port 80 ; vérifie la santé des instances sur `/` toutes les 15 s |
| **Auto Scaling group** | De 2 à 3 instances `t3.micro` sous Amazon Linux 2023, avec une cible de 50 % de CPU moyen |

### Sécurité

- Le security group des instances n'accepte le port 80 que depuis celui de l'ALB. Une instance n'est donc pas joignable directement, même avec une IP publique.
- Aucun port SSH n'est ouvert.
- IMDSv2 est obligatoire sur les instances.
- Le bucket d'état est versionné, chiffré (AES256) et bloque tout accès public.

## Structure du dépôt

```text
.
├── bootstrap/            # Module racine 1 : bucket S3 de l'état distant
│   └── main.tf
└── infra/                # Module racine 2 : l'infrastructure
    ├── backend.tf        # Versions requises et backend S3
    ├── main.tf           # Provider, assemblage des modules, outputs
    └── modules/
        ├── network/      # VPC, subnets, routes, endpoint S3
        └── compute/      # Security groups, ALB, launch template, Auto Scaling
```

Les deux modules racines sont indépendants :

- **`bootstrap/`** s'applique une seule fois. Son état est local et ignoré par Git : il n'existe que sur la machine qui l'a appliqué.
- **`infra/`** stocke son état dans le bucket créé par `bootstrap/`, sous la clé `foundation/dev/terraform.tfstate`.

## Prérequis

- [Terraform](https://developer.hashicorp.com/terraform/install) 1.11 ou plus récent
- Un compte AWS et des identifiants configurés (`aws configure`, profil SSO ou variables d'environnement)
- Des droits sur EC2, VPC, Elastic Load Balancing, Auto Scaling et S3, ainsi que la lecture des paramètres SSM publics
- [AWS CLI](https://docs.aws.amazon.com/cli/), utile pour vérifier les identifiants et pour les commandes d'exploitation

Le provider AWS doit être en version 6 : le code utilise `data.aws_region.current.region`, absent de la version 5. Les fichiers de verrouillage fixent la version 6.75.0.

## Déploiement

Toutes les commandes se lancent depuis la racine du dépôt.

### 1. Vérifier les identifiants AWS

```bash
aws sts get-caller-identity
```

### 2. Créer le bucket d'état

À faire une seule fois, et seulement si le bucket n'existe pas encore. Le nom doit être unique dans tout AWS.

```bash
terraform -chdir=bootstrap init
terraform -chdir=bootstrap apply -var bucket_name=<nom-du-bucket>
```

Conservez ensuite `bootstrap/terraform.tfstate` en lieu sûr.

### 3. Renseigner le backend

Un bloc `backend` n'accepte pas de variables. Reportez donc le nom du bucket dans [`infra/backend.tf`](infra/backend.tf) :

```hcl
backend "s3" {
  bucket = "<nom-du-bucket>"
  # ...
}
```

Si vous avez créé le bucket dans une autre région que `us-east-1`, modifiez aussi `region` dans ce bloc.

### 4. Déployer l'infrastructure

```bash
terraform -chdir=infra init
terraform -chdir=infra plan
terraform -chdir=infra apply
```

### 5. Tester

```bash
curl "$(terraform -chdir=infra output -raw alb_url)"
```

La réponse attendue est `<h1>Hello from ...</h1>`. Le nom d'hôte change selon l'instance qui répond. Après le premier déploiement, patientez quelques minutes, le temps que nginx s'installe et que les instances soient déclarées saines.

## Configuration

### Variables des modules racines

| Module | Variable | Défaut | Description |
|---|---|---|---|
| `bootstrap` | `bucket_name` | aucun (obligatoire) | Nom du bucket d'état |
| `bootstrap` | `region` | `us-east-1` | Région du bucket |
| `infra` | `region` | `us-east-1` | Région de l'infrastructure |

### Variables du module `network`

| Variable | Défaut | Description |
|---|---|---|
| `name` | obligatoire | Préfixe des noms de ressources |
| `azs` | obligatoire | Zones de disponibilité ; une paire de subnets par zone |
| `vpc_cidr` | `10.0.0.0/16` | Plage d'adresses du VPC |

### Variables du module `compute`

| Variable | Défaut | Description |
|---|---|---|
| `name` | obligatoire | Préfixe des noms de ressources |
| `vpc_id` | obligatoire | VPC cible |
| `public_subnet_ids` | obligatoire | Subnets de l'ALB et des instances |
| `instance_type` | `t3.micro` | Type d'instance (x86_64) |
| `min_size` | `2` | Nombre minimal d'instances |
| `desired_size` | `2` | Nombre d'instances souhaité |
| `max_size` | `3` | Nombre maximal d'instances |
| `allowed_cidr` | `0.0.0.0/0` | Plage autorisée à joindre l'ALB |

Les variables des modules ne sont pas exposées par `infra/` : elles se règlent dans [`infra/main.tf`](infra/main.tf). Par exemple, pour réserver l'accès à votre adresse IP :

```hcl
module "compute" {
  source            = "./modules/compute"
  name              = "foundation"
  vpc_id            = module.network.vpc_id
  public_subnet_ids = module.network.public_subnet_ids
  allowed_cidr      = "203.0.113.10/32"
}
```

### Outputs de `infra`

| Output | Description |
|---|---|
| `alb_url` | URL publique de l'application |
| `vpc_id` | Identifiant du VPC |
| `azs` | Zones de disponibilité utilisées |
| `account_arn` | ARN de l'identité AWS qui exécute Terraform |

## Exploitation

### Formater et valider

```bash
terraform fmt -recursive
terraform -chdir=infra validate
```

Pour valider sans identifiants AWS, dans une copie du dépôt qui n'est pas encore initialisée :

```bash
terraform -chdir=infra init -backend=false
terraform -chdir=infra validate
```

### Propager un changement aux instances

Une modification du script de démarrage, de l'AMI ou du type d'instance crée une nouvelle version du launch template, mais **ne remplace pas les instances en cours**. Pour les renouveler :

```bash
aws autoscaling start-instance-refresh \
  --region us-east-1 \
  --auto-scaling-group-name foundation-asg
```

### Mises à jour de l'AMI

L'AMI est la dernière version d'Amazon Linux 2023, lue dans SSM. Un `plan` peut donc annoncer une modification du launch template sans changement de code : c'est normal.

### Tags

Les `default_tags` du provider n'atteignent pas les instances lancées par l'Auto Scaling group. Les mêmes tags sont répétés dans `tag_specifications`, dans le module `compute` : modifiez les deux endroits ensemble.

## Choix de conception

| Choix | Raison |
|---|---|
| **Pas de NAT gateway** | Elle est facturée à l'heure et au volume. Les instances sortent par l'Internet Gateway avec une IP publique. |
| **IP publiques explicites** | Les IPv4 publiques sont payantes. Les subnets n'en attribuent pas automatiquement ; seul le launch template en demande. |
| **Deux instances au minimum** | Garde une instance par zone après une réduction de capacité. |
| **Verrouillage natif S3** | `use_lockfile` évite de gérer une table DynamoDB. |
| **`bootstrap/` séparé** | Le bucket doit exister avant que `infra/` puisse y stocker son état. |

> [!WARNING]
> Déplacer les instances vers les subnets privés fait échouer l'installation de nginx au démarrage, sauf si vous ajoutez un autre chemin de sortie, comme une NAT gateway.

## Coûts

Cette infrastructure est facturée tant qu'elle existe, même sans trafic. Les principaux postes sont :

- l'ALB, à l'heure et selon le trafic traité ;
- les 2 à 3 instances `t3.micro` et leurs volumes EBS ;
- les IPv4 publiques des instances et de l'ALB, à 0,005 $ par heure chacune.

Le VPC, l'Internet Gateway et l'endpoint S3 de type gateway n'ont pas de coût horaire. Utilisez l'[AWS Pricing Calculator](https://calculator.aws/) pour obtenir une estimation à jour, et détruisez l'infrastructure quand vous ne l'utilisez pas.

## Destruction

```bash
terraform -chdir=infra destroy
```

Le bucket d'état n'est pas concerné. Il est protégé par `prevent_destroy`, donc `terraform -chdir=bootstrap destroy` échoue volontairement. Pour le supprimer, détruisez d'abord `infra/`, retirez cette protection, puis videz le bucket de toutes ses versions d'objets.

## Dépannage

| Symptôme | Cause probable et solution |
|---|---|
| `init` échoue avec une erreur d'accès au bucket | Identifiants absents ou expirés, ou nom de bucket incorrect dans `infra/backend.tf` |
| `Error acquiring the state lock` | Une autre exécution est en cours, ou un verrou est resté après une interruption. Dans ce second cas seulement : `terraform -chdir=infra force-unlock <LOCK_ID>` |
| L'ALB répond `502` ou `503` | Instances en cours de démarrage, ou nginx non installé. Vérifiez l'état du target group `foundation-tg` |
| L'URL ne répond pas | Votre IP est hors de `allowed_cidr`, ou vous utilisez `https://` alors que seul HTTP est configuré |
| Une modification n'apparaît pas sur les instances | Elles n'ont pas été renouvelées ; voir [Propager un changement aux instances](#propager-un-changement-aux-instances) |
| Erreur sur l'attribut `region` de `aws_region` | Provider AWS antérieur à la version 6 |

## Limites et évolutions possibles

- **HTTPS** : ajouter un certificat ACM, un listener sur le port 443 et une redirection depuis le port 80.
- **Subnets privés** : y placer les instances une fois un chemin de sortie disponible.
- **Accès aux instances** : ajouter un rôle IAM pour utiliser SSM Session Manager.
- **Renouvellement automatique** : ajouter un bloc `instance_refresh` à l'Auto Scaling group.
- **Observabilité** : ajouter des alarmes CloudWatch et les journaux d'accès de l'ALB.
- **Intégration continue** : automatiser `fmt`, `validate` et `plan` ; le dépôt n'a ni CI ni tests.
- **Version du provider** : resserrer la contrainte `>= 5.0` à `>= 6.0`, qui correspond au besoin réel.

## Conventions

- Commentaires et descriptions de variables en français, sans accents.
- Identifiants de ressources et messages de commit en anglais.
- Commits au format [Conventional Commits](https://www.conventionalcommits.org/), avec le composant comme portée : `feat(network): ...`, `fix(compute): ...`.
