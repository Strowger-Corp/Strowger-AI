# Strowger-AI Manual Test Runner
$ErrorActionPreference = "Stop"
$baseUrl = "http://127.0.0.1:8001/api/v1/process"

function Invoke-DocTopicsTest {
    param(
        [string]$Name,
        [string]$Message,
        [hashtable]$Context
    )

    $payload = @{
        message = $Message
        context = $Context
    } | ConvertTo-Json -Depth 6

    $bytes = [System.Text.Encoding]::UTF8.GetBytes($payload)

    try {
        $response = Invoke-RestMethod -Uri $baseUrl -Method Post -ContentType "application/json; charset=utf-8" -Body $bytes
        $json = $response.response | ConvertFrom-Json

        $ok = $null -ne $json.topics -and $json.topics.Count -gt 0
        [PSCustomObject]@{
            Test   = $Name
            Status = if ($ok) { "PASS" } else { "FAIL" }
            Note   = if ($ok) { "topics returned" } else { "no topics" }
        }
    }
    catch {
        [PSCustomObject]@{
            Test   = $Name
            Status = "FAIL"
            Note   = $_.Exception.Message
        }
    }
}

function Invoke-ChatTest {
    param([string]$Name, [string]$Message)

    $payload = @{
        message = $Message
        context = @{}
    } | ConvertTo-Json -Depth 5

    $bytes = [System.Text.Encoding]::UTF8.GetBytes($payload)

    try {
        $response = Invoke-RestMethod -Uri $baseUrl -Method Post -ContentType "application/json; charset=utf-8" -Body $bytes
        $ok = $null -ne $response.response -and $response.response.Length -gt 0
        [PSCustomObject]@{
            Test   = $Name
            Status = if ($ok) { "PASS" } else { "FAIL" }
            Note   = if ($ok) { "chat response OK" } else { "empty response" }
        }
    }
    catch {
        [PSCustomObject]@{
            Test   = $Name
            Status = "FAIL"
            Note   = $_.Exception.Message
        }
    }
}

$results = @()

# 1) doc_topics via context.task
$results += Invoke-DocTopicsTest -Name "doc_topics (task forced)" -Message "ignored" -Context @{
    task = "doc_topics"
    text = "Budget, facture, conformité, audit et sécurité."
    topK = 5
    language = "fr"
    mode = "fast"
}

# 2) doc_topics via router (no task)
$results += Invoke-DocTopicsTest -Name "doc_topics (LLM routing)" -Message "Peux-tu extraire les sujets principaux de ce document ?" -Context @{
    text = "Le football est un sport collectif. Il a un impact culturel, économique et social."
    topK = 6
    language = "fr"
    mode = "fast"
}

# 3) Long article (football)
$longDoc = @"
Le football est bien plus qu’un simple sport : c’est un langage universel qui relie des millions de personnes à travers le monde. Dans de nombreuses régions, il représente une culture, une identité, et parfois même un espoir collectif. Que ce soit dans les stades, dans les rues, ou sur des terrains improvisés, le football rassemble des joueurs de tous âges et de toutes origines autour d’une passion commune.

Sur le plan social, le football joue un rôle majeur. Il favorise l’inclusion, la cohésion, et permet de créer des liens durables entre les individus. Dans certains quartiers, il agit comme un facteur de stabilité et d’éducation : les jeunes apprennent la discipline, le respect des règles et la coopération. Pour beaucoup, il constitue un moyen d’expression et un espace de liberté.

Sur le plan économique, le football est devenu une industrie à part entière. Clubs, sponsors, droits télévisés et merchandising génèrent des revenus importants et créent des emplois. Les grandes compétitions internationales sont des événements majeurs qui stimulent l’économie locale et attirent des millions de spectateurs.

Au-delà de l’aspect professionnel, le football reste un sport accessible. Un ballon suffit pour jouer, ce qui en fait une activité populaire dans tous les pays, quel que soit le niveau de développement. C’est un sport qui enseigne l’esprit d’équipe, l’effort, la persévérance, mais aussi l’acceptation de la défaite et la capacité à se relever.

Enfin, le football est porteur de valeurs. Il incarne le dépassement de soi, la solidarité et l’émotion collective. Un match peut unir un peuple, créer des souvenirs historiques et transmettre des messages de paix ou de lutte contre les discriminations.

En résumé, le football n’est pas seulement un jeu : il est un vecteur culturel, social et économique majeur, qui continue d’influencer les sociétés modernes et de rassembler les individus autour d’une passion commune.
"@

$results += Invoke-DocTopicsTest -Name "doc_topics (long article)" -Message "Peux-tu extraire les sujets principaux ?" -Context @{
    text = $longDoc
    topK = 8
    language = "fr"
    mode = "fast"
}

# 4) Chat normal
$results += Invoke-ChatTest -Name "chat normal" -Message "Salut, comment ça va ?"

# 5) Empty doc (should fail)
try {
    $payload = @{
        message = "Analyse ce document"
        context = @{
            text = ""
            topK = 5
            language = "fr"
            mode = "fast"
        }
    } | ConvertTo-Json -Depth 5
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($payload)
    $response = Invoke-RestMethod -Uri $baseUrl -Method Post -ContentType "application/json; charset=utf-8" -Body $bytes

    $ok = $response.response -match "Document topic detection requires non-empty text"
    $results += [PSCustomObject]@{
        Test   = "empty document"
        Status = if ($ok) { "PASS" } else { "FAIL" }
        Note   = if ($ok) { "error correctly returned" } else { "unexpected response" }
    }
}
catch {
    $results += [PSCustomObject]@{
        Test   = "empty document"
        Status = "FAIL"
        Note   = $_.Exception.Message
    }
}

Write-Host ""
Write-Host "===== Manual Test Report =====" -ForegroundColor Cyan
$results | Format-Table -AutoSize
