#!/usr/bin/env bash
# Azure Cloud Shell (Bash) or local CLI. GET/list only. Do not enable shell tracing.
set -euo pipefail
export AZURE_CORE_ONLY_SHOW_ERRORS=true
region=koreacentral
az account show --query "{state:state,cloud:environmentName}" --output table
sub=$(az account show --query id --output tsv)
[[ $sub =~ ^[0-9a-fA-F-]{36}$ ]] || exit 2
az rest --method get --url "https://management.azure.com/subscriptions/$sub?api-version=2022-12-01" \
  --query "{state:state,quota:subscriptionPolicies.quotaId,limit:subscriptionPolicies.spendingLimit}" --output table
for ns in Microsoft.Compute Microsoft.Network; do
  az provider show --namespace "$ns" --query "{provider:namespace,state:registrationState}" --output table
done
az vm list-usage --location "$region" --query "[?name.value=='cores'||name.value=='standardBSFamily'||name.value=='virtualMachines'].{quota:name.value,used:currentValue,maximum:limit}" --output table
az vm list-skus --location "$region" --resource-type virtualMachines --size Standard_B2s --all \
  --query "[?name=='Standard_B2s'].{sku:name,restrictions:restrictions[].{type:type,reason:reasonCode,regions:values}}" --output json
echo 'No resources created. Check remaining credits separately. Need 6 regional and B-series vCPUs.'
