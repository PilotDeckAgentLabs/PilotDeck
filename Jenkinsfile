pipeline {
    agent { label 'linux' }
    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        timeout(time: 45, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '20'))
    }
    parameters {
        booleanParam(name: 'DEPLOY', defaultValue: false, description: 'Deploy the tested main revision to production')
    }
    stages {
        stage('Checkout') {
            steps {
                script {
                    def checkoutInfo = checkout scm
                    env.GIT_COMMIT = checkoutInfo.GIT_COMMIT
                    env.GIT_BRANCH = checkoutInfo.GIT_BRANCH
                }
            }
        }
        stage('Prepare') {
            steps { sh 'python3 scripts/ci.py prepare' }
        }
        stage('Verify') {
            steps { sh 'python3 scripts/ci.py test' }
        }
        stage('Build and package') {
            steps {
                sh 'python3 scripts/ci.py build'
                archiveArtifacts artifacts: '.ci/artifacts/pilotdeck.tar.gz,.ci/artifacts/pilotdeck.tar.gz.sha256', fingerprint: true
            }
        }
        stage('Deploy') {
            when {
                expression {
                    params.DEPLOY && !env.CHANGE_ID && !env.TAG_NAME &&
                        (env.BRANCH_NAME ? env.BRANCH_NAME == 'main' : env.GIT_BRANCH == 'origin/main')
                }
            }
            steps {
                timeout(time: 10, unit: 'MINUTES') {
                    input message: "Deploy PilotDeck ${env.GIT_COMMIT} to production?", ok: 'Deploy'
                }
                withCredentials([sshUserPrivateKey(
                    credentialsId: 'pilotdeck-deploy',
                    keyFileVariable: 'PILOTDECK_SSH_KEY',
                    usernameVariable: 'PILOTDECK_SSH_USER'
                )]) {
                    sh 'bash scripts/publish.sh'
                }
            }
        }
    }
}
